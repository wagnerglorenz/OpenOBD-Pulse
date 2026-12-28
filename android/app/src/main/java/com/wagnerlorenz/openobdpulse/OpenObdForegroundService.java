package com.wagnerlorenz.openobdpulse;

import android.Manifest;
import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.app.Service;
import android.bluetooth.BluetoothAdapter;
import android.bluetooth.BluetoothDevice;
import android.bluetooth.BluetoothManager;
import android.bluetooth.BluetoothSocket;
import android.content.Context;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.content.pm.ServiceInfo;
import android.location.Location;
import android.location.LocationListener;
import android.location.LocationManager;
import android.os.Build;
import android.os.Bundle;
import android.os.IBinder;
import android.os.Looper;
import android.os.PowerManager;
import android.os.SystemClock;
import android.util.Log;
import androidx.annotation.Nullable;
import androidx.core.app.NotificationCompat;
import androidx.core.content.ContextCompat;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.nio.charset.StandardCharsets;
import java.util.Locale;
import java.util.UUID;

public class OpenObdForegroundService extends Service {

    private static final String TAG = "OpenObdFgService";

    public static final String CHANNEL_ID = "openobd_bg_channel";
    public static final int NOTIF_ID = 4207;

    public static final String ACTION_START = "com.wagnerlorenz.openobdpulse.ACTION_START";
    public static final String ACTION_UPDATE = "com.wagnerlorenz.openobdpulse.ACTION_UPDATE";
    public static final String ACTION_STOP = "com.wagnerlorenz.openobdpulse.ACTION_STOP";

    public static final String EXTRA_TITLE = "title";
    public static final String EXTRA_TEXT = "text";
    public static final String EXTRA_NOTIFY_STOP = "notifyStop";

    private static final String DEFAULT_TITLE = "OpenOBD Pulse";
    private static final String DEFAULT_TEXT = "Gravando telemetria em 2º plano";

    private static final long GPS_MIN_TIME_MS = 1500L;
    private static final float GPS_MIN_DIST_M = 2f;
    private static final long NETWORK_MIN_TIME_MS = 2000L;
    private static final float NETWORK_MIN_DIST_M = 5f;
    private static final long WAKELOCK_TIMEOUT_MS = 8L * 60L * 60L * 1000L;

    private static final UUID SPP_UUID = UUID.fromString("00001101-0000-1000-8000-00805f9b34fb");

    private static final Object BT_LOCK = new Object();
    private static volatile boolean serviceRunning = false;
    private static volatile BluetoothSocket pendingSocket = null;
    private static BluetoothSocket btSocket = null;
    private static InputStream btIn = null;
    private static OutputStream btOut = null;
    private static String connectedAddress = null;

    private NotificationManager notificationManager;
    private LocationManager locationManager;
    private PowerManager.WakeLock wakeLock;
    private boolean locationUpdatesActive = false;
    private boolean foregroundStarted = false;
    private String currentTitle = DEFAULT_TITLE;
    private String currentText = DEFAULT_TEXT;

    private final LocationListener locationListener = new LocationListener() {
        @Override
        public void onLocationChanged(Location loc) {
            if (loc == null) {
                return;
            }
            Double speedMps = loc.hasSpeed() ? (double) loc.getSpeed() : null;
            Double headingDeg = loc.hasBearing() ? (double) loc.getBearing() : null;
            Double accuracyM = loc.hasAccuracy() ? (double) loc.getAccuracy() : null;
            OpenObdBackgroundPlugin.notifyLocation(
                loc.getLatitude(),
                loc.getLongitude(),
                speedMps,
                headingDeg,
                accuracyM,
                loc.getTime()
            );
        }

        @Override
        public void onStatusChanged(String provider, int status, Bundle extras) {}

        @Override
        public void onProviderEnabled(String provider) {}

        @Override
        public void onProviderDisabled(String provider) {}
    };

    public static boolean isRunning() {
        return serviceRunning;
    }

    public static boolean isSppConnected() {
        synchronized (BT_LOCK) {
            return btSocket != null && btSocket.isConnected();
        }
    }

    public static String getConnectedAddress() {
        synchronized (BT_LOCK) {
            return connectedAddress;
        }
    }

    public static void connectSpp(Context context, String address) throws IOException {
        if (context == null) {
            throw new IOException("Contexto Android indisponível.");
        }
        if (address == null || address.trim().isEmpty()) {
            throw new IOException("Endereço Bluetooth vazio.");
        }
        String normalizedAddress = address.trim().toUpperCase(Locale.ROOT);

        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.S) {
            if (
                ContextCompat.checkSelfPermission(context, Manifest.permission.BLUETOOTH_CONNECT) !=
                PackageManager.PERMISSION_GRANTED
            ) {
                throw new SecurityException("Permissão BLUETOOTH_CONNECT não concedida.");
            }
        }

        BluetoothManager btManager = (BluetoothManager) context.getSystemService(Context.BLUETOOTH_SERVICE);
        BluetoothAdapter adapter = btManager != null ? btManager.getAdapter() : null;
        if (adapter == null) {
            throw new IOException("Bluetooth não disponível neste dispositivo.");
        }
        if (!adapter.isEnabled()) {
            throw new IOException("Bluetooth está desligado.");
        }

        disconnectSpp();

        final BluetoothDevice device;
        try {
            device = adapter.getRemoteDevice(normalizedAddress);
        } catch (IllegalArgumentException e) {
            throw new IOException("Endereço MAC Bluetooth inválido: " + normalizedAddress, e);
        }

        try {
            if (adapter.isDiscovering()) {
                adapter.cancelDiscovery();
            }
        } catch (SecurityException ignored) {
            // Optional if BLUETOOTH_SCAN isn't granted
        }

        BluetoothSocket socket = null;
        IOException firstError = null;

        try {
            socket = device.createRfcommSocketToServiceRecord(SPP_UUID);
            pendingSocket = socket;
            socket.connect();
        } catch (IOException e) {
            firstError = e;
            closeQuietly(socket);
            socket = null;
            pendingSocket = null;
        }

        if (socket == null) {
            try {
                socket = device.createInsecureRfcommSocketToServiceRecord(SPP_UUID);
                pendingSocket = socket;
                socket.connect();
            } catch (IOException secondError) {
                closeQuietly(socket);
                pendingSocket = null;
                String detail = firstError != null
                    ? firstError.getMessage() + " | fallback inseguro: " + secondError.getMessage()
                    : secondError.getMessage();
                throw new IOException("Não foi possível conectar via SPP RFCOMM: " + detail, secondError);
            }
        }

        try {
            InputStream in = socket.getInputStream();
            OutputStream out = socket.getOutputStream();
            synchronized (BT_LOCK) {
                pendingSocket = null;
                btSocket = socket;
                btIn = in;
                btOut = out;
                connectedAddress = normalizedAddress;
            }
        } catch (IOException ioEx) {
            pendingSocket = null;
            closeQuietly(socket);
            throw new IOException("Falha ao abrir streams Bluetooth SPP: " + ioEx.getMessage(), ioEx);
        }
    }

    public static void disconnectSpp() {
        BluetoothSocket pending = pendingSocket;
        pendingSocket = null;
        closeQuietly(pending);

        synchronized (BT_LOCK) {
            closeQuietly(btIn);
            closeQuietly(btOut);
            closeQuietly(btSocket);
            btIn = null;
            btOut = null;
            btSocket = null;
            connectedAddress = null;
        }
    }

    public static String sendObdCommand(String cmd, int timeoutMs) throws IOException {
        String clean = cmd == null ? "" : cmd.trim();
        if (clean.isEmpty()) {
            return "";
        }
        String upper = clean.toUpperCase(Locale.ROOT);
        if ("04".equals(upper) || upper.startsWith("04 ")) {
            return "BLOCKED";
        }

        int clampedTimeout = Math.max(250, Math.min(timeoutMs, 15000));

        synchronized (BT_LOCK) {
            if (btSocket == null || !btSocket.isConnected() || btIn == null || btOut == null) {
                throw new IOException("Bluetooth SPP não conectado.");
            }

            // Drain stale bytes from any previous timed-out command
            byte[] drainBuf = new byte[256];
            int avail = btIn.available();
            while (avail > 0) {
                int read = btIn.read(drainBuf, 0, Math.min(drainBuf.length, avail));
                if (read <= 0) {
                    break;
                }
                avail = btIn.available();
            }

            byte[] payload = (clean + "\r").getBytes(StandardCharsets.US_ASCII);
            btOut.write(payload);
            btOut.flush();

            StringBuilder sb = new StringBuilder();
            byte[] buf = new byte[256];
            long deadline = SystemClock.elapsedRealtime() + clampedTimeout;

            while (SystemClock.elapsedRealtime() < deadline) {
                int ready = btIn.available();
                if (ready > 0) {
                    int toRead = Math.min(buf.length, ready);
                    int n = btIn.read(buf, 0, toRead);
                    if (n < 0) {
                        throw new IOException("Conexão SPP encerrada pelo adaptador.");
                    }
                    if (n > 0) {
                        String chunk = new String(buf, 0, n, StandardCharsets.US_ASCII);
                        sb.append(chunk);
                        if (chunk.indexOf('>') >= 0) {
                            break;
                        }
                    }
                } else {
                    try {
                        Thread.sleep(15);
                    } catch (InterruptedException e) {
                        Thread.currentThread().interrupt();
                        break;
                    }
                }
            }

            return sb.toString();
        }
    }

    private static void closeQuietly(@Nullable AutoCloseable closeable) {
        if (closeable == null) {
            return;
        }
        try {
            closeable.close();
        } catch (Exception ignored) {}
    }

    @Override
    public void onCreate() {
        super.onCreate();
        notificationManager = (NotificationManager) getSystemService(Context.NOTIFICATION_SERVICE);
        locationManager = (LocationManager) getSystemService(Context.LOCATION_SERVICE);
        createNotificationChannel();
    }

    @Override
    public int onStartCommand(@Nullable Intent intent, int flags, int startId) {
        String action = intent != null ? intent.getAction() : ACTION_START;

        if (ACTION_STOP.equals(action)) {
            boolean notifyStop = intent.getBooleanExtra(EXTRA_NOTIFY_STOP, true);
            shutdownEverything(notifyStop);
            return START_NOT_STICKY;
        }

        if (intent != null) {
            String extraTitle = intent.getStringExtra(EXTRA_TITLE);
            String extraText = intent.getStringExtra(EXTRA_TEXT);
            if (extraTitle != null && !extraTitle.trim().isEmpty()) {
                currentTitle = extraTitle.trim();
            }
            if (extraText != null && !extraText.trim().isEmpty()) {
                currentText = extraText.trim();
            }
        }

        Notification notif = buildNotification(currentTitle, currentText);

        if (ACTION_UPDATE.equals(action) && foregroundStarted) {
            updateNotificationInternal(notif);
            return START_NOT_STICKY;
        }

        startForegroundSafely(notif);
        serviceRunning = true;
        acquireWakeLock();
        startLocationUpdates();
        return START_NOT_STICKY;
    }

    @Override
    public void onTaskRemoved(Intent rootIntent) {
        Log.i(TAG, "App removed from recents — shutting down foreground service and Bluetooth SPP.");
        shutdownEverything(true);
        super.onTaskRemoved(rootIntent);
    }

    @Override
    public void onDestroy() {
        cleanupResourcesOnly();
        super.onDestroy();
    }

    @Nullable
    @Override
    public IBinder onBind(Intent intent) {
        return null;
    }

    private void createNotificationChannel() {
        if (Build.VERSION.SDK_INT < Build.VERSION_CODES.O || notificationManager == null) {
            return;
        }
        NotificationChannel channel = new NotificationChannel(
            CHANNEL_ID,
            "Telemetria em 2º plano",
            NotificationManager.IMPORTANCE_LOW
        );
        channel.setDescription("Mantém GPS e OBD-II ativos com tela apagada ou música tocando.");
        channel.setSound(null, null);
        channel.enableVibration(false);
        channel.enableLights(false);
        channel.setShowBadge(false);
        notificationManager.createNotificationChannel(channel);
    }

    private Notification buildNotification(String title, String text) {
        Intent openIntent = new Intent(this, MainActivity.class);
        openIntent.setFlags(Intent.FLAG_ACTIVITY_SINGLE_TOP | Intent.FLAG_ACTIVITY_CLEAR_TOP);
        PendingIntent openPendingIntent = PendingIntent.getActivity(
            this,
            0,
            openIntent,
            PendingIntent.FLAG_IMMUTABLE | PendingIntent.FLAG_UPDATE_CURRENT
        );

        Intent stopIntent = new Intent(this, OpenObdForegroundService.class);
        stopIntent.setAction(ACTION_STOP);
        stopIntent.putExtra(EXTRA_NOTIFY_STOP, true);
        PendingIntent stopPendingIntent = PendingIntent.getService(
            this,
            1,
            stopIntent,
            PendingIntent.FLAG_IMMUTABLE | PendingIntent.FLAG_UPDATE_CURRENT
        );

        return new NotificationCompat.Builder(this, CHANNEL_ID)
            .setSmallIcon(android.R.drawable.ic_menu_mylocation)
            .setContentTitle(title)
            .setContentText(text)
            .setStyle(new NotificationCompat.BigTextStyle().bigText(text))
            .setOngoing(true)
            .setOnlyAlertOnce(true)
            .setSilent(true)
            .setPriority(NotificationCompat.PRIORITY_LOW)
            .setCategory(NotificationCompat.CATEGORY_SERVICE)
            .setContentIntent(openPendingIntent)
            .addAction(0, "⏹ Parar", stopPendingIntent)
            .build();
    }

    private void updateNotificationInternal(Notification notif) {
        if (notificationManager == null) {
            return;
        }
        try {
            notificationManager.notify(NOTIF_ID, notif);
        } catch (SecurityException se) {
            Log.w(TAG, "Unable to update notification (permission missing): " + se.getMessage());
        }
    }

    private void startForegroundSafely(Notification notif) {
        try {
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q) {
                int fgType = 0;
                if (hasLocationPermission()) {
                    fgType |= ServiceInfo.FOREGROUND_SERVICE_TYPE_LOCATION;
                }
                if (hasConnectedDevicePermission()) {
                    fgType |= ServiceInfo.FOREGROUND_SERVICE_TYPE_CONNECTED_DEVICE;
                }
                if (fgType != 0) {
                    startForeground(NOTIF_ID, notif, fgType);
                    foregroundStarted = true;
                } else if (Build.VERSION.SDK_INT < Build.VERSION_CODES.UPSIDE_DOWN_CAKE) {
                    startForeground(NOTIF_ID, notif);
                    foregroundStarted = true;
                } else {
                    Log.w(TAG, "Android 14+: neither location nor Bluetooth permission granted yet; skipping typed startForeground.");
                    try {
                        startForeground(NOTIF_ID, notif);
                        foregroundStarted = true;
                    } catch (RuntimeException e) {
                        Log.w(TAG, "Plain startForeground blocked on Android 14+: " + e.getMessage());
                        updateNotificationInternal(notif);
                    }
                }
            } else {
                startForeground(NOTIF_ID, notif);
                foregroundStarted = true;
            }
        } catch (SecurityException se) {
            Log.w(TAG, "SecurityException on startForeground: " + se.getMessage());
            try {
                startForeground(NOTIF_ID, notif);
                foregroundStarted = true;
            } catch (RuntimeException fallbackErr) {
                Log.w(TAG, "Fallback startForeground failed: " + fallbackErr.getMessage());
            }
        } catch (RuntimeException re) {
            Log.w(TAG, "RuntimeException on startForeground: " + re.getMessage());
        }
    }

    private boolean hasLocationPermission() {
        return (
            ContextCompat.checkSelfPermission(this, Manifest.permission.ACCESS_FINE_LOCATION) ==
            PackageManager.PERMISSION_GRANTED ||
            ContextCompat.checkSelfPermission(this, Manifest.permission.ACCESS_COARSE_LOCATION) ==
            PackageManager.PERMISSION_GRANTED
        );
    }

    private boolean hasFineLocationPermission() {
        return (
            ContextCompat.checkSelfPermission(this, Manifest.permission.ACCESS_FINE_LOCATION) ==
            PackageManager.PERMISSION_GRANTED
        );
    }

    private boolean hasConnectedDevicePermission() {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.S) {
            return (
                ContextCompat.checkSelfPermission(this, Manifest.permission.BLUETOOTH_CONNECT) ==
                PackageManager.PERMISSION_GRANTED
            );
        }
        return (
            ContextCompat.checkSelfPermission(this, Manifest.permission.BLUETOOTH) ==
            PackageManager.PERMISSION_GRANTED
        );
    }

    private void acquireWakeLock() {
        if (wakeLock != null && wakeLock.isHeld()) {
            return;
        }
        try {
            PowerManager pm = (PowerManager) getSystemService(Context.POWER_SERVICE);
            if (pm != null) {
                wakeLock = pm.newWakeLock(PowerManager.PARTIAL_WAKE_LOCK, "OpenObdPulse:TelemetryWakeLock");
                wakeLock.setReferenceCounted(false);
                wakeLock.acquire(WAKELOCK_TIMEOUT_MS);
            }
        } catch (Exception e) {
            Log.w(TAG, "Unable to acquire wake lock: " + e.getMessage());
        }
    }

    private void releaseWakeLock() {
        if (wakeLock != null) {
            try {
                if (wakeLock.isHeld()) {
                    wakeLock.release();
                }
            } catch (Exception ignored) {}
            wakeLock = null;
        }
    }

    private void startLocationUpdates() {
        if (locationUpdatesActive || locationManager == null) {
            return;
        }
        if (!hasLocationPermission()) {
            Log.w(TAG, "Location permission not granted; native GPS listener skipped.");
            return;
        }

        boolean registered = false;
        boolean gpsEnabled = false;

        try {
            gpsEnabled = locationManager.isProviderEnabled(LocationManager.GPS_PROVIDER);
        } catch (Exception ignored) {}

        if (hasFineLocationPermission() && gpsEnabled) {
            try {
                locationManager.requestLocationUpdates(
                    LocationManager.GPS_PROVIDER,
                    GPS_MIN_TIME_MS,
                    GPS_MIN_DIST_M,
                    locationListener,
                    Looper.getMainLooper()
                );
                registered = true;
            } catch (SecurityException | IllegalArgumentException e) {
                Log.w(TAG, "Unable to start GPS_PROVIDER updates: " + e.getMessage());
            }
        }

        if (!registered) {
            try {
                if (locationManager.isProviderEnabled(LocationManager.NETWORK_PROVIDER)) {
                    locationManager.requestLocationUpdates(
                        LocationManager.NETWORK_PROVIDER,
                        NETWORK_MIN_TIME_MS,
                        NETWORK_MIN_DIST_M,
                        locationListener,
                        Looper.getMainLooper()
                    );
                    registered = true;
                }
            } catch (SecurityException | IllegalArgumentException e) {
                Log.w(TAG, "Unable to start NETWORK_PROVIDER fallback: " + e.getMessage());
            }
        }

        locationUpdatesActive = registered;
    }

    private void stopLocationUpdates() {
        if (locationManager != null && locationUpdatesActive) {
            try {
                locationManager.removeUpdates(locationListener);
            } catch (Exception ignored) {}
        }
        locationUpdatesActive = false;
    }

    private void cleanupResourcesOnly() {
        serviceRunning = false;
        foregroundStarted = false;
        stopLocationUpdates();
        disconnectSpp();
        releaseWakeLock();
        if (notificationManager != null) {
            try {
                notificationManager.cancel(NOTIF_ID);
            } catch (Exception ignored) {}
        }
    }

    private void shutdownEverything(boolean notifyPlugin) {
        cleanupResourcesOnly();
        if (notifyPlugin) {
            OpenObdBackgroundPlugin.notifyServiceStopped("stopped");
        }
        try {
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.N) {
                stopForeground(STOP_FOREGROUND_REMOVE);
            } else {
                stopForeground(true);
            }
        } catch (Exception ignored) {}
        stopSelf();
    }
}

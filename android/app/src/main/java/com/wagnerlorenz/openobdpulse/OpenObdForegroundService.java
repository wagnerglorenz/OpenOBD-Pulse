package com.wagnerlorenz.openobdpulse;

import android.Manifest;
import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.app.Service;
import android.bluetooth.BluetoothAdapter;
import android.bluetooth.BluetoothDevice;
import android.bluetooth.BluetoothGatt;
import android.bluetooth.BluetoothGattCallback;
import android.bluetooth.BluetoothGattCharacteristic;
import android.bluetooth.BluetoothGattDescriptor;
import android.bluetooth.BluetoothGattService;
import android.bluetooth.BluetoothManager;
import android.bluetooth.BluetoothProfile;
import android.bluetooth.BluetoothSocket;
import android.bluetooth.BluetoothStatusCodes;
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
import java.util.List;
import java.util.Locale;
import java.util.UUID;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.TimeUnit;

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
    private static final UUID CCCD_UUID = UUID.fromString("00002902-0000-1000-8000-00805f9b34fb");

    // Known ELM327 BLE profiles: { serviceUuid, notifyUuid, writeUuid }
    private static final UUID[][] KNOWN_BLE_PROFILES = new UUID[][] {
        {
            UUID.fromString("0000fff0-0000-1000-8000-00805f9b34fb"),
            UUID.fromString("0000fff1-0000-1000-8000-00805f9b34fb"),
            UUID.fromString("0000fff2-0000-1000-8000-00805f9b34fb")
        },
        {
            UUID.fromString("0000ffe0-0000-1000-8000-00805f9b34fb"),
            UUID.fromString("0000ffe1-0000-1000-8000-00805f9b34fb"),
            UUID.fromString("0000ffe1-0000-1000-8000-00805f9b34fb")
        },
        {
            UUID.fromString("000018f0-0000-1000-8000-00805f9b34fb"),
            UUID.fromString("00002af0-0000-1000-8000-00805f9b34fb"),
            UUID.fromString("00002af1-0000-1000-8000-00805f9b34fb")
        },
        {
            UUID.fromString("e7810a71-73ae-499d-8c15-faa9aef0c3f2"),
            UUID.fromString("bef8d6c9-9c21-4c9e-b632-bd58c1009f9f"),
            UUID.fromString("bef8d6c9-9c21-4c9e-b632-bd58c1009f9f")
        }
    };

    private static final Object BT_LOCK = new Object();
    private static volatile boolean serviceRunning = false;
    private static volatile BluetoothSocket pendingSocket = null;
    private static BluetoothSocket btSocket = null;
    private static InputStream btIn = null;
    private static OutputStream btOut = null;
    private static String connectedAddress = null;

    // BLE GATT state
    private static final Object BLE_LOCK = new Object();
    private static final Object BLE_CMD_LOCK = new Object();
    private static final StringBuilder BLE_RX_BUFFER = new StringBuilder();
    private static volatile BluetoothGatt bleGatt = null;
    private static volatile BluetoothGattCharacteristic bleNotifyChar = null;
    private static volatile BluetoothGattCharacteristic bleWriteChar = null;
    private static volatile String bleConnectedAddress = null;
    private static volatile boolean bleReady = false;
    private static volatile CountDownLatch bleReadyLatch = null;
    private static volatile String bleConnectError = null;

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

    public static boolean isBleConnected() {
        synchronized (BLE_LOCK) {
            return bleGatt != null && bleReady;
        }
    }

    private static boolean hasNotifyProp(BluetoothGattCharacteristic ch) {
        if (ch == null) {
            return false;
        }
        int props = ch.getProperties();
        return (
            (props & BluetoothGattCharacteristic.PROPERTY_NOTIFY) != 0 ||
            (props & BluetoothGattCharacteristic.PROPERTY_INDICATE) != 0
        );
    }

    private static boolean hasWriteProp(BluetoothGattCharacteristic ch) {
        if (ch == null) {
            return false;
        }
        int props = ch.getProperties();
        return (
            (props & BluetoothGattCharacteristic.PROPERTY_WRITE) != 0 ||
            (props & BluetoothGattCharacteristic.PROPERTY_WRITE_NO_RESPONSE) != 0
        );
    }

    private static boolean isStandardBleService(UUID uuid) {
        if (uuid == null) {
            return true;
        }
        String s = uuid.toString().toLowerCase(Locale.ROOT);
        return (
            s.startsWith("00001800-") ||
            s.startsWith("00001801-") ||
            s.startsWith("0000180a-") ||
            s.startsWith("0000180f-")
        );
    }

    private static void appendBleRx(byte[] data) {
        if (data == null || data.length == 0) {
            return;
        }
        String chunk = new String(data, StandardCharsets.US_ASCII);
        synchronized (BLE_LOCK) {
            BLE_RX_BUFFER.append(chunk);
            BLE_LOCK.notifyAll();
        }
    }

    private static void failBleSetup(String message) {
        bleConnectError = message;
        bleReady = false;
        CountDownLatch latch = bleReadyLatch;
        if (latch != null) {
            latch.countDown();
        }
        synchronized (BLE_LOCK) {
            BLE_LOCK.notifyAll();
        }
    }

    private static final BluetoothGattCallback BLE_CALLBACK = new BluetoothGattCallback() {
        @Override
        public void onConnectionStateChange(BluetoothGatt gatt, int status, int newState) {
            if (gatt != bleGatt) {
                return;
            }
            if (status != BluetoothGatt.GATT_SUCCESS && newState == BluetoothProfile.STATE_DISCONNECTED) {
                Log.w(TAG, "BLE connection failed/dropped (status=" + status + ")");
                failBleSetup("Conexão BLE encerrada (status " + status + ").");
                return;
            }
            if (newState == BluetoothProfile.STATE_CONNECTED) {
                try {
                    boolean started = gatt.discoverServices();
                    if (!started) {
                        failBleSetup("Falha ao iniciar descoberta de serviços GATT.");
                    }
                } catch (SecurityException se) {
                    failBleSetup("Sem permissão BLUETOOTH_CONNECT para descobrir serviços BLE.");
                }
            } else if (newState == BluetoothProfile.STATE_DISCONNECTED) {
                failBleSetup("Adaptador BLE desconectado.");
            }
        }

        @Override
        public void onServicesDiscovered(BluetoothGatt gatt, int status) {
            if (gatt != bleGatt) {
                return;
            }
            if (status != BluetoothGatt.GATT_SUCCESS) {
                failBleSetup("Falha na descoberta de serviços BLE (status " + status + ").");
                return;
            }

            BluetoothGattCharacteristic notifyChar = null;
            BluetoothGattCharacteristic writeChar = null;

            // 1. Try known ELM327 BLE UUID profiles
            for (UUID[] profile : KNOWN_BLE_PROFILES) {
                BluetoothGattService svc = gatt.getService(profile[0]);
                if (svc == null) {
                    continue;
                }
                BluetoothGattCharacteristic candNotify = svc.getCharacteristic(profile[1]);
                BluetoothGattCharacteristic candWrite = svc.getCharacteristic(profile[2]);
                if (hasNotifyProp(candNotify) && hasWriteProp(candWrite)) {
                    notifyChar = candNotify;
                    writeChar = candWrite;
                    break;
                }
                // Some clones swap notify/write UUIDs under FFF0
                if (hasNotifyProp(candWrite) && hasWriteProp(candNotify)) {
                    notifyChar = candWrite;
                    writeChar = candNotify;
                    break;
                }
            }

            // 2. Fallback: first non-standard service containing both notify and write chars
            if (notifyChar == null || writeChar == null) {
                List<BluetoothGattService> services = gatt.getServices();
                if (services != null) {
                    for (BluetoothGattService svc : services) {
                        if (isStandardBleService(svc.getUuid())) {
                            continue;
                        }
                        BluetoothGattCharacteristic svcNotify = null;
                        BluetoothGattCharacteristic svcWrite = null;
                        for (BluetoothGattCharacteristic ch : svc.getCharacteristics()) {
                            if (svcNotify == null && hasNotifyProp(ch)) {
                                svcNotify = ch;
                            }
                            if (svcWrite == null && hasWriteProp(ch)) {
                                svcWrite = ch;
                            }
                        }
                        if (svcNotify != null && svcWrite != null) {
                            notifyChar = svcNotify;
                            writeChar = svcWrite;
                            break;
                        }
                    }

                    // 3. Last resort across any non-standard service
                    if (notifyChar == null || writeChar == null) {
                        for (BluetoothGattService svc : services) {
                            if (isStandardBleService(svc.getUuid())) {
                                continue;
                            }
                            for (BluetoothGattCharacteristic ch : svc.getCharacteristics()) {
                                if (notifyChar == null && hasNotifyProp(ch)) {
                                    notifyChar = ch;
                                }
                                if (writeChar == null && hasWriteProp(ch)) {
                                    writeChar = ch;
                                }
                            }
                        }
                    }
                }
            }

            if (notifyChar == null || writeChar == null) {
                failBleSetup("Características OBD-II (notify/write) não encontradas neste dispositivo BLE.");
                return;
            }

            bleNotifyChar = notifyChar;
            bleWriteChar = writeChar;

            try {
                boolean notifySet = gatt.setCharacteristicNotification(notifyChar, true);
                if (!notifySet) {
                    Log.w(TAG, "setCharacteristicNotification returned false for " + notifyChar.getUuid());
                }
                BluetoothGattDescriptor cccd = notifyChar.getDescriptor(CCCD_UUID);
                if (cccd == null) {
                    bleReady = true;
                    CountDownLatch latch = bleReadyLatch;
                    if (latch != null) {
                        latch.countDown();
                    }
                    return;
                }

                byte[] cccdVal = (notifyChar.getProperties() & BluetoothGattCharacteristic.PROPERTY_NOTIFY) != 0
                    ? BluetoothGattDescriptor.ENABLE_NOTIFICATION_VALUE
                    : BluetoothGattDescriptor.ENABLE_INDICATION_VALUE;

                boolean writeInitiated;
                if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
                    writeInitiated = gatt.writeDescriptor(cccd, cccdVal) == BluetoothStatusCodes.SUCCESS;
                } else {
                    writeInitiated = writeDescriptorLegacy(gatt, cccd, cccdVal);
                }
                if (!writeInitiated) {
                    failBleSetup("Não foi possível ativar notificações BLE (CCCD).");
                }
            } catch (SecurityException se) {
                failBleSetup("Sem permissão BLUETOOTH_CONNECT para configurar notificações BLE.");
            }
        }

        @Override
        public void onDescriptorWrite(BluetoothGatt gatt, BluetoothGattDescriptor descriptor, int status) {
            if (gatt != bleGatt) {
                return;
            }
            if (status == BluetoothGatt.GATT_SUCCESS) {
                bleReady = true;
                CountDownLatch latch = bleReadyLatch;
                if (latch != null) {
                    latch.countDown();
                }
            } else {
                failBleSetup("Falha ao habilitar notificações BLE (CCCD status " + status + ").");
            }
        }

        @Override
        public void onCharacteristicChanged(BluetoothGatt gatt, BluetoothGattCharacteristic characteristic) {
            if (gatt != bleGatt) {
                return;
            }
            appendBleRx(characteristic.getValue());
        }

        @Override
        public void onCharacteristicChanged(
            BluetoothGatt gatt,
            BluetoothGattCharacteristic characteristic,
            byte[] value
        ) {
            if (gatt != bleGatt) {
                return;
            }
            appendBleRx(value);
        }
    };

    @SuppressWarnings("deprecation")
    private static boolean writeDescriptorLegacy(
        BluetoothGatt gatt,
        BluetoothGattDescriptor cccd,
        byte[] value
    ) {
        cccd.setValue(value);
        return gatt.writeDescriptor(cccd);
    }

    @SuppressWarnings("deprecation")
    private static boolean writeCharacteristicLegacy(
        BluetoothGatt gatt,
        BluetoothGattCharacteristic ch,
        byte[] value,
        int writeType
    ) {
        ch.setWriteType(writeType);
        ch.setValue(value);
        return gatt.writeCharacteristic(ch);
    }

    public static void connectBle(Context context, String address) throws IOException {
        if (context == null) {
            throw new IOException("Contexto Android indisponível.");
        }
        if (address == null || address.trim().isEmpty()) {
            throw new IOException("Endereço Bluetooth BLE vazio.");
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

        disconnectBle();

        final BluetoothDevice device;
        try {
            device = adapter.getRemoteDevice(normalizedAddress);
        } catch (IllegalArgumentException e) {
            throw new IOException("Endereço MAC BLE inválido: " + normalizedAddress, e);
        }

        CountDownLatch latch = new CountDownLatch(1);
        synchronized (BLE_LOCK) {
            BLE_RX_BUFFER.setLength(0);
            bleReady = false;
            bleConnectError = null;
            bleReadyLatch = latch;
            bleNotifyChar = null;
            bleWriteChar = null;
            bleConnectedAddress = normalizedAddress;
        }

        BluetoothGatt gatt;
        try {
            gatt = device.connectGatt(
                context.getApplicationContext(),
                false,
                BLE_CALLBACK,
                BluetoothDevice.TRANSPORT_LE
            );
        } catch (SecurityException se) {
            disconnectBle();
            throw new SecurityException("Sem permissão Bluetooth para conectar BLE: " + se.getMessage(), se);
        }

        if (gatt == null) {
            disconnectBle();
            throw new IOException("connectGatt retornou nulo para " + normalizedAddress);
        }

        synchronized (BLE_LOCK) {
            bleGatt = gatt;
        }

        boolean completed;
        try {
            completed = latch.await(15, TimeUnit.SECONDS);
        } catch (InterruptedException ie) {
            Thread.currentThread().interrupt();
            disconnectBle();
            throw new IOException("Conexão BLE interrompida.", ie);
        }

        if (!completed || !bleReady) {
            String err = bleConnectError != null
                ? bleConnectError
                : "Tempo esgotado (15s) aguardando serviços GATT BLE.";
            disconnectBle();
            throw new IOException(err);
        }
    }

    public static void disconnectBle() {
        BluetoothGatt gattToClose;
        CountDownLatch latchToRelease;
        synchronized (BLE_LOCK) {
            gattToClose = bleGatt;
            bleGatt = null;
            bleNotifyChar = null;
            bleWriteChar = null;
            bleConnectedAddress = null;
            bleReady = false;
            latchToRelease = bleReadyLatch;
            bleReadyLatch = null;
            BLE_RX_BUFFER.setLength(0);
            BLE_LOCK.notifyAll();
        }
        if (latchToRelease != null) {
            latchToRelease.countDown();
        }
        if (gattToClose != null) {
            try {
                gattToClose.disconnect();
            } catch (Exception ignored) {}
            try {
                gattToClose.close();
            } catch (Exception ignored) {}
        }
    }

    public static String sendBleCommand(String cmd, int timeoutMs) throws IOException {
        String clean = cmd == null ? "" : cmd.trim();
        if (clean.isEmpty()) {
            return "";
        }
        String upper = clean.toUpperCase(Locale.ROOT);
        if ("04".equals(upper) || upper.startsWith("04 ")) {
            return "BLOCKED";
        }

        int clampedTimeout = Math.max(250, Math.min(timeoutMs, 15000));

        synchronized (BLE_CMD_LOCK) {
            BluetoothGatt gatt;
            BluetoothGattCharacteristic writeChar;
            synchronized (BLE_LOCK) {
                if (bleGatt == null || !bleReady || bleWriteChar == null) {
                    throw new IOException("Bluetooth BLE não conectado.");
                }
                gatt = bleGatt;
                writeChar = bleWriteChar;
                BLE_RX_BUFFER.setLength(0);
            }

            int writeProps = writeChar.getProperties();
            int writeType = (writeProps & BluetoothGattCharacteristic.PROPERTY_WRITE_NO_RESPONSE) != 0
                ? BluetoothGattCharacteristic.WRITE_TYPE_NO_RESPONSE
                : BluetoothGattCharacteristic.WRITE_TYPE_DEFAULT;

            byte[] payload = (clean + "\r").getBytes(StandardCharsets.US_ASCII);
            int maxChunk = 20;
            try {
                for (int offset = 0; offset < payload.length; offset += maxChunk) {
                    int end = Math.min(payload.length, offset + maxChunk);
                    byte[] chunk = new byte[end - offset];
                    System.arraycopy(payload, offset, chunk, 0, chunk.length);

                    boolean initiated;
                    if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
                        initiated =
                            gatt.writeCharacteristic(writeChar, chunk, writeType) == BluetoothStatusCodes.SUCCESS;
                    } else {
                        initiated = writeCharacteristicLegacy(gatt, writeChar, chunk, writeType);
                    }
                    if (!initiated) {
                        throw new IOException("Falha ao enviar comando BLE (" + clean + ").");
                    }
                    if (end < payload.length) {
                        try {
                            Thread.sleep(20);
                        } catch (InterruptedException ie) {
                            Thread.currentThread().interrupt();
                            break;
                        }
                    }
                }
            } catch (SecurityException se) {
                throw new IOException("Sem permissão BLUETOOTH_CONNECT para enviar comando BLE.", se);
            }

            long deadline = SystemClock.elapsedRealtime() + clampedTimeout;
            synchronized (BLE_LOCK) {
                while (SystemClock.elapsedRealtime() < deadline) {
                    if (BLE_RX_BUFFER.indexOf(">") >= 0) {
                        break;
                    }
                    if (!bleReady || bleGatt == null) {
                        throw new IOException("Conexão BLE encerrada durante o comando.");
                    }
                    long remaining = deadline - SystemClock.elapsedRealtime();
                    if (remaining <= 0) {
                        break;
                    }
                    try {
                        BLE_LOCK.wait(Math.min(remaining, 100L));
                    } catch (InterruptedException ie) {
                        Thread.currentThread().interrupt();
                        break;
                    }
                }
                return BLE_RX_BUFFER.toString();
            }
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
        disconnectBle();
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

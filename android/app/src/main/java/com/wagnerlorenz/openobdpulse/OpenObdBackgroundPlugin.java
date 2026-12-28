package com.wagnerlorenz.openobdpulse;

import android.Manifest;
import android.bluetooth.BluetoothAdapter;
import android.bluetooth.BluetoothDevice;
import android.bluetooth.BluetoothManager;
import android.bluetooth.le.BluetoothLeScanner;
import android.bluetooth.le.ScanCallback;
import android.bluetooth.le.ScanRecord;
import android.bluetooth.le.ScanResult;
import android.content.Context;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.os.Build;
import android.os.Handler;
import android.os.Looper;
import androidx.core.content.ContextCompat;
import com.getcapacitor.JSArray;
import com.getcapacitor.JSObject;
import com.getcapacitor.Plugin;
import com.getcapacitor.PluginCall;
import com.getcapacitor.PluginMethod;
import com.getcapacitor.annotation.CapacitorPlugin;
import com.getcapacitor.annotation.Permission;
import com.getcapacitor.annotation.PermissionCallback;
import java.lang.ref.WeakReference;
import java.util.ArrayList;
import java.util.List;
import java.util.Locale;
import java.util.Set;
import java.util.concurrent.ConcurrentHashMap;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.atomic.AtomicBoolean;
import org.json.JSONObject;

@CapacitorPlugin(
    name = "OpenObdBackground",
    permissions = {
        @Permission(
            alias = "location",
            strings = { Manifest.permission.ACCESS_FINE_LOCATION, Manifest.permission.ACCESS_COARSE_LOCATION }
        ),
        @Permission(alias = "notifications", strings = { Manifest.permission.POST_NOTIFICATIONS }),
        @Permission(
            alias = "bluetooth",
            strings = { Manifest.permission.BLUETOOTH_CONNECT, Manifest.permission.BLUETOOTH_SCAN }
        )
    }
)
public class OpenObdBackgroundPlugin extends Plugin {

    private static WeakReference<OpenObdBackgroundPlugin> instanceRef = new WeakReference<>(null);
    private static final ExecutorService BT_EXECUTOR = Executors.newSingleThreadExecutor();

    @Override
    public void load() {
        super.load();
        instanceRef = new WeakReference<>(this);
    }

    @Override
    protected void handleOnDestroy() {
        OpenObdBackgroundPlugin current = instanceRef.get();
        if (current == this) {
            instanceRef.clear();
        }
        super.handleOnDestroy();
    }

    public static void notifyLocation(
        double lat,
        double lon,
        Double speedMps,
        Double headingDeg,
        Double accuracyM,
        long timeMs
    ) {
        OpenObdBackgroundPlugin plugin = instanceRef.get();
        if (plugin == null) {
            return;
        }
        JSObject payload = new JSObject();
        payload.put("latitude", lat);
        payload.put("longitude", lon);
        payload.put("speed", speedMps != null ? speedMps.doubleValue() : JSONObject.NULL);
        payload.put("heading", headingDeg != null ? headingDeg.doubleValue() : JSONObject.NULL);
        payload.put("accuracy", accuracyM != null ? accuracyM.doubleValue() : JSONObject.NULL);
        payload.put("time", timeMs);
        plugin.notifyListeners("locationUpdate", payload);
    }

    public static void notifyServiceStopped(String reason) {
        OpenObdBackgroundPlugin plugin = instanceRef.get();
        if (plugin == null) {
            return;
        }
        JSObject payload = new JSObject();
        payload.put("reason", reason != null ? reason : "stopped");
        plugin.notifyListeners("serviceStopped", payload);
    }

    private boolean hasLocationPermission() {
        Context ctx = getContext();
        return (
            ContextCompat.checkSelfPermission(ctx, Manifest.permission.ACCESS_FINE_LOCATION) ==
            PackageManager.PERMISSION_GRANTED
        );
    }

    private boolean hasBluetoothConnectPermission() {
        if (Build.VERSION.SDK_INT < Build.VERSION_CODES.S) {
            return true;
        }
        return (
            ContextCompat.checkSelfPermission(getContext(), Manifest.permission.BLUETOOTH_CONNECT) ==
            PackageManager.PERMISSION_GRANTED
        );
    }

    private boolean hasBluetoothPermissions() {
        if (Build.VERSION.SDK_INT < Build.VERSION_CODES.S) {
            return true;
        }
        Context ctx = getContext();
        return (
            ContextCompat.checkSelfPermission(ctx, Manifest.permission.BLUETOOTH_CONNECT) ==
            PackageManager.PERMISSION_GRANTED &&
            ContextCompat.checkSelfPermission(ctx, Manifest.permission.BLUETOOTH_SCAN) ==
            PackageManager.PERMISSION_GRANTED
        );
    }

    private boolean hasNotificationPermission() {
        if (Build.VERSION.SDK_INT < Build.VERSION_CODES.TIRAMISU) {
            return true;
        }
        return (
            ContextCompat.checkSelfPermission(getContext(), Manifest.permission.POST_NOTIFICATIONS) ==
            PackageManager.PERMISSION_GRANTED
        );
    }

    private JSObject buildPermissionStatus() {
        JSObject status = new JSObject();
        status.put("location", hasLocationPermission());
        status.put("bluetooth", hasBluetoothConnectPermission());
        status.put("notifications", hasNotificationPermission());
        return status;
    }

    @Override
    @PluginMethod
    public void requestPermissions(PluginCall call) {
        List<String> aliases = new ArrayList<>();
        if (!hasLocationPermission()) {
            aliases.add("location");
        }
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.S && !hasBluetoothPermissions()) {
            aliases.add("bluetooth");
        }
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU && !hasNotificationPermission()) {
            aliases.add("notifications");
        }

        if (aliases.isEmpty() || getActivity() == null) {
            call.resolve(buildPermissionStatus());
            return;
        }

        String[] aliasArray = aliases.toArray(new String[0]);
        getActivity().runOnUiThread(() -> {
            try {
                requestPermissionForAliases(aliasArray, call, "onPermissionsResult");
            } catch (Exception e) {
                call.resolve(buildPermissionStatus());
            }
        });
    }

    @PermissionCallback
    private void onPermissionsResult(PluginCall call) {
        if (call != null) {
            call.resolve(buildPermissionStatus());
        }
    }

    @PluginMethod
    public void startService(PluginCall call) {
        Context ctx = getContext();
        String title = call.getString("title", "OpenOBD Pulse");
        String text = call.getString("text", "Gravando telemetria em 2º plano");

        Intent intent = new Intent(ctx, OpenObdForegroundService.class);
        intent.setAction(OpenObdForegroundService.ACTION_START);
        intent.putExtra(OpenObdForegroundService.EXTRA_TITLE, title);
        intent.putExtra(OpenObdForegroundService.EXTRA_TEXT, text);

        try {
            ContextCompat.startForegroundService(ctx, intent);
            JSObject res = new JSObject();
            res.put("started", true);
            call.resolve(res);
        } catch (Exception e) {
            call.reject("Falha ao iniciar serviço em 2º plano: " + e.getMessage(), e);
        }
    }

    @PluginMethod
    public void updateNotification(PluginCall call) {
        if (!OpenObdForegroundService.isRunning()) {
            JSObject res = new JSObject();
            res.put("updated", false);
            call.resolve(res);
            return;
        }

        Context ctx = getContext();
        Intent intent = new Intent(ctx, OpenObdForegroundService.class);
        intent.setAction(OpenObdForegroundService.ACTION_UPDATE);
        String title = call.getString("title");
        String text = call.getString("text");
        if (title != null) {
            intent.putExtra(OpenObdForegroundService.EXTRA_TITLE, title);
        }
        if (text != null) {
            intent.putExtra(OpenObdForegroundService.EXTRA_TEXT, text);
        }

        try {
            ctx.startService(intent);
            JSObject res = new JSObject();
            res.put("updated", true);
            call.resolve(res);
        } catch (Exception e) {
            JSObject res = new JSObject();
            res.put("updated", false);
            call.resolve(res);
        }
    }

    @PluginMethod
    public void stopService(PluginCall call) {
        Context ctx = getContext();
        if (OpenObdForegroundService.isRunning()) {
            Intent stopIntent = new Intent(ctx, OpenObdForegroundService.class);
            stopIntent.setAction(OpenObdForegroundService.ACTION_STOP);
            stopIntent.putExtra(OpenObdForegroundService.EXTRA_NOTIFY_STOP, false);
            try {
                ctx.startService(stopIntent);
            } catch (Exception e) {
                try {
                    ctx.stopService(new Intent(ctx, OpenObdForegroundService.class));
                } catch (Exception ignored) {}
                OpenObdForegroundService.disconnectSpp();
                OpenObdForegroundService.disconnectBle();
            }
        } else {
            OpenObdForegroundService.disconnectSpp();
            OpenObdForegroundService.disconnectBle();
        }
        JSObject res = new JSObject();
        res.put("stopped", true);
        call.resolve(res);
    }

    @PluginMethod
    public void listPairedBluetooth(PluginCall call) {
        if (!hasBluetoothConnectPermission()) {
            call.reject("Permissão BLUETOOTH_CONNECT não concedida.");
            return;
        }

        BluetoothManager btManager = (BluetoothManager) getContext().getSystemService(Context.BLUETOOTH_SERVICE);
        BluetoothAdapter adapter = btManager != null ? btManager.getAdapter() : null;
        if (adapter == null) {
            call.reject("Bluetooth não disponível neste dispositivo.");
            return;
        }
        if (!adapter.isEnabled()) {
            call.reject("Bluetooth está desligado. Ative-o nas configurações.");
            return;
        }

        JSArray devices = new JSArray();
        try {
            Set<BluetoothDevice> bonded = adapter.getBondedDevices();
            if (bonded != null) {
                for (BluetoothDevice dev : bonded) {
                    JSObject item = new JSObject();
                    String name = dev.getName();
                    item.put("name", (name != null && !name.trim().isEmpty()) ? name : "Dispositivo Bluetooth");
                    item.put("address", dev.getAddress());
                    devices.put(item);
                }
            }
        } catch (SecurityException se) {
            call.reject("Sem permissão para listar dispositivos Bluetooth: " + se.getMessage(), se);
            return;
        }

        JSObject res = new JSObject();
        res.put("devices", devices);
        call.resolve(res);
    }

    @PluginMethod
    public void connectSpp(PluginCall call) {
        String address = call.getString("address");
        if (address == null || address.trim().isEmpty()) {
            call.reject("Endereço MAC Bluetooth inválido.");
            return;
        }
        String trimmed = address.trim().toUpperCase(Locale.ROOT);
        Context appCtx = getContext().getApplicationContext();

        BT_EXECUTOR.execute(() -> {
            try {
                OpenObdForegroundService.connectSpp(appCtx, trimmed);
                JSObject res = new JSObject();
                res.put("connected", true);
                res.put("address", trimmed);
                call.resolve(res);
            } catch (SecurityException se) {
                call.reject("Sem permissão Bluetooth: " + se.getMessage(), se);
            } catch (Exception e) {
                call.reject("Falha ao conectar SPP (" + trimmed + "): " + e.getMessage(), e);
            }
        });
    }

    @PluginMethod
    public void disconnectSpp(PluginCall call) {
        BT_EXECUTOR.execute(() -> {
            OpenObdForegroundService.disconnectSpp();
            JSObject res = new JSObject();
            res.put("disconnected", true);
            call.resolve(res);
        });
    }

    @PluginMethod
    public void sendObdCommand(PluginCall call) {
        String rawCmd = call.getString("command");
        if (rawCmd == null || rawCmd.trim().isEmpty()) {
            call.reject("Comando OBD vazio.");
            return;
        }
        String cmd = rawCmd.trim();
        String upper = cmd.toUpperCase(Locale.ROOT);
        if ("04".equals(upper) || upper.startsWith("04 ")) {
            JSObject blocked = new JSObject();
            blocked.put("response", "BLOCKED");
            call.resolve(blocked);
            return;
        }

        Integer timeoutObj = call.getInt("timeoutMs", 2500);
        int timeoutMs = timeoutObj != null ? timeoutObj : 2500;

        BT_EXECUTOR.execute(() -> {
            try {
                String response = OpenObdForegroundService.sendObdCommand(cmd, timeoutMs);
                JSObject res = new JSObject();
                res.put("response", response);
                call.resolve(res);
            } catch (Exception e) {
                call.reject("Erro OBD SPP: " + e.getMessage(), e);
            }
        });
    }

    @PluginMethod
    public void scanBleDevices(PluginCall call) {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.S) {
            if (!hasBluetoothPermissions()) {
                call.reject("Permissões BLUETOOTH_SCAN / BLUETOOTH_CONNECT não concedidas.");
                return;
            }
        } else if (!hasLocationPermission()) {
            call.reject("Permissão de localização necessária para buscar dispositivos BLE no Android < 12.");
            return;
        }

        BluetoothManager btManager = (BluetoothManager) getContext().getSystemService(Context.BLUETOOTH_SERVICE);
        BluetoothAdapter adapter = btManager != null ? btManager.getAdapter() : null;
        if (adapter == null) {
            call.reject("Bluetooth não disponível neste dispositivo.");
            return;
        }
        if (!adapter.isEnabled()) {
            call.reject("Bluetooth está desligado. Ative-o nas configurações.");
            return;
        }

        BluetoothLeScanner scanner = adapter.getBluetoothLeScanner();
        if (scanner == null) {
            call.reject("Scanner BLE indisponível neste dispositivo.");
            return;
        }

        ConcurrentHashMap<String, JSObject> found = new ConcurrentHashMap<>();
        AtomicBoolean finished = new AtomicBoolean(false);
        Handler mainHandler = new Handler(Looper.getMainLooper());

        ScanCallback scanCallback = new ScanCallback() {
            @Override
            public void onScanResult(int callbackType, ScanResult result) {
                if (result == null || result.getDevice() == null) {
                    return;
                }
                BluetoothDevice device = result.getDevice();
                String addr = device.getAddress();
                if (addr == null || addr.trim().isEmpty()) {
                    return;
                }
                String mac = addr.trim().toUpperCase(Locale.ROOT);
                String name = null;
                try {
                    name = device.getName();
                } catch (SecurityException ignored) {}
                if (name == null || name.trim().isEmpty()) {
                    ScanRecord rec = result.getScanRecord();
                    if (rec != null) {
                        name = rec.getDeviceName();
                    }
                }
                String displayName = (name != null && !name.trim().isEmpty()) ? name.trim() : "Dispositivo BLE";
                int rssi = result.getRssi();

                JSObject existing = found.get(mac);
                if (existing != null) {
                    String prevName = existing.getString("name", "");
                    if (!"Dispositivo BLE".equals(prevName) && "Dispositivo BLE".equals(displayName)) {
                        displayName = prevName;
                    }
                    int prevRssi = existing.getInteger("rssi", -127);
                    if (rssi < prevRssi) {
                        rssi = prevRssi;
                    }
                }

                JSObject item = new JSObject();
                item.put("name", displayName);
                item.put("address", mac);
                item.put("rssi", rssi);
                found.put(mac, item);
            }

            @Override
            public void onScanFailed(int errorCode) {
                if (finished.compareAndSet(false, true)) {
                    try {
                        scanner.stopScan(this);
                    } catch (Exception ignored) {}
                    call.reject("Falha no scan BLE (código " + errorCode + ").");
                }
            }
        };

        try {
            scanner.startScan(scanCallback);
        } catch (SecurityException se) {
            call.reject("Sem permissão para iniciar scan BLE: " + se.getMessage(), se);
            return;
        } catch (IllegalStateException ise) {
            call.reject("Bluetooth indisponível para scan BLE: " + ise.getMessage(), ise);
            return;
        }

        mainHandler.postDelayed(() -> {
            if (!finished.compareAndSet(false, true)) {
                return;
            }
            try {
                scanner.stopScan(scanCallback);
            } catch (Exception ignored) {}
            JSArray devices = new JSArray();
            for (JSObject item : found.values()) {
                devices.put(item);
            }
            JSObject res = new JSObject();
            res.put("devices", devices);
            call.resolve(res);
        }, 3500L);
    }

    @PluginMethod
    public void connectBle(PluginCall call) {
        String address = call.getString("address");
        if (address == null || address.trim().isEmpty()) {
            call.reject("Endereço MAC BLE inválido.");
            return;
        }
        String trimmed = address.trim().toUpperCase(Locale.ROOT);
        Context appCtx = getContext().getApplicationContext();

        BT_EXECUTOR.execute(() -> {
            try {
                OpenObdForegroundService.connectBle(appCtx, trimmed);
                JSObject res = new JSObject();
                res.put("connected", true);
                res.put("address", trimmed);
                call.resolve(res);
            } catch (SecurityException se) {
                call.reject("Sem permissão Bluetooth BLE: " + se.getMessage(), se);
            } catch (Exception e) {
                call.reject("Falha ao conectar BLE (" + trimmed + "): " + e.getMessage(), e);
            }
        });
    }

    @PluginMethod
    public void disconnectBle(PluginCall call) {
        BT_EXECUTOR.execute(() -> {
            OpenObdForegroundService.disconnectBle();
            JSObject res = new JSObject();
            res.put("disconnected", true);
            call.resolve(res);
        });
    }

    @PluginMethod
    public void sendBleCommand(PluginCall call) {
        String rawCmd = call.getString("command");
        if (rawCmd == null || rawCmd.trim().isEmpty()) {
            call.reject("Comando OBD BLE vazio.");
            return;
        }
        String cmd = rawCmd.trim();
        String upper = cmd.toUpperCase(Locale.ROOT);
        if ("04".equals(upper) || upper.startsWith("04 ")) {
            JSObject blocked = new JSObject();
            blocked.put("response", "BLOCKED");
            call.resolve(blocked);
            return;
        }

        Integer timeoutObj = call.getInt("timeoutMs", 2500);
        int timeoutMs = timeoutObj != null ? timeoutObj : 2500;

        BT_EXECUTOR.execute(() -> {
            try {
                String response = OpenObdForegroundService.sendBleCommand(cmd, timeoutMs);
                JSObject res = new JSObject();
                res.put("response", response);
                call.resolve(res);
            } catch (Exception e) {
                call.reject("Erro OBD BLE: " + e.getMessage(), e);
            }
        });
    }
}

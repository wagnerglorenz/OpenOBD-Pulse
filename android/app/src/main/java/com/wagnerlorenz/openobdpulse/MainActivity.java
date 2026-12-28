package com.wagnerlorenz.openobdpulse;

import android.os.Bundle;
import com.getcapacitor.BridgeActivity;

public class MainActivity extends BridgeActivity {

    @Override
    public void onCreate(Bundle savedInstanceState) {
        registerPlugin(OpenObdBackgroundPlugin.class);
        super.onCreate(savedInstanceState);
    }
}

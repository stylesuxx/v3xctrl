package com.v3xctrl.viewer.ui.screens

import android.app.Activity
import android.content.pm.ActivityInfo
import android.content.res.Configuration
import android.graphics.Color as AndroidColor
import android.view.SurfaceHolder
import android.view.SurfaceView
import android.view.WindowManager
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.padding
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalConfiguration
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.core.view.WindowCompat
import androidx.core.view.WindowInsetsCompat
import androidx.core.view.WindowInsetsControllerCompat
import com.v3xctrl.viewer.R
import com.v3xctrl.viewer.control.ControlState
import com.v3xctrl.viewer.control.SimulationScenario
import com.v3xctrl.viewer.control.ViewerState
import com.v3xctrl.viewer.control.applySimulation
import com.v3xctrl.viewer.data.ControlSettings
import com.v3xctrl.viewer.data.GeneralSettings
import com.v3xctrl.viewer.data.OsdSettings
import kotlinx.coroutines.delay

private const val SIMULATION_TICK_MS = 200L

/**
 * The real landscape and portrait viewers, driven by [SimulationScenario]
 * instead of a session. The video area stays black and carries a label so a
 * simulated session is never mistaken for a live one.
 */
@Composable
fun SimulatedViewerScreen(
    osdSettings: OsdSettings,
    generalSettings: GeneralSettings,
    controlSettings: ControlSettings,
    onBack: () -> Unit,
    onNavigateToGeneral: () -> Unit,
    onNavigateToNetwork: () -> Unit,
    onNavigateToFrequencies: () -> Unit,
    onNavigateToOSD: () -> Unit,
    onNavigateToControl: () -> Unit,
    modifier: Modifier = Modifier
) {
    val context = LocalContext.current
    val isLandscape = LocalConfiguration.current.orientation == Configuration.ORIENTATION_LANDSCAPE

    val viewerState = remember { ViewerState() }
    val controlState = remember { ControlState() }
    val startTimeMs = remember { System.currentTimeMillis() }
    var fps by remember { mutableIntStateOf(0) }
    var showVideoBlank by remember { mutableStateOf(false) }

    LaunchedEffect(Unit) {
        while (true) {
            val telemetry = SimulationScenario.valuesAt(System.currentTimeMillis() - startTimeMs)
            viewerState.applySimulation(telemetry)
            fps = telemetry.fps
            showVideoBlank = telemetry.isVideoBlank
            delay(SIMULATION_TICK_MS)
        }
    }

    val surfaceView = remember {
        SurfaceView(context).apply {
            isFocusable = false
            isFocusableInTouchMode = false
            holder.addCallback(BlackSurfaceCallback)
        }
    }

    DisposableEffect(isLandscape) {
        val window = (context as? Activity)?.window
        val insetsController = window?.let { WindowCompat.getInsetsController(it, it.decorView) }

        if (isLandscape) {
            insetsController?.hide(WindowInsetsCompat.Type.systemBars())
            insetsController?.systemBarsBehavior =
                WindowInsetsControllerCompat.BEHAVIOR_SHOW_TRANSIENT_BARS_BY_SWIPE
        } else {
            insetsController?.show(WindowInsetsCompat.Type.systemBars())
        }

        onDispose {
            insetsController?.show(WindowInsetsCompat.Type.systemBars())
        }
    }

    DisposableEffect(Unit) {
        val activity = context as? Activity
        activity?.requestedOrientation = ActivityInfo.SCREEN_ORIENTATION_SENSOR
        activity?.window?.addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)

        onDispose {
            activity?.requestedOrientation = ActivityInfo.SCREEN_ORIENTATION_PORTRAIT
            activity?.window?.clearFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)
        }
    }

    Box(modifier = modifier.fillMaxSize()) {
        if (isLandscape) {
            LandscapeViewer(
                surfaceView = surfaceView,
                showVideoBlank = showVideoBlank,
                controlState = controlState,
                viewerState = viewerState,
                motionController = null,
                isMotionMode = false,
                isGamepadMode = false,
                spectatorMode = false,
                pipelineStartTime = startTimeMs,
                osdSettings = osdSettings,
                fps = fps,
                touchSteeringInvert = controlSettings.touchSteeringInvert,
                touchThrottleInvert = controlSettings.touchThrottleInvert
            )
        } else {
            PortraitViewer(
                surfaceView = surfaceView,
                showVideoBlank = showVideoBlank,
                viewerState = viewerState,
                udpReceiver = null,
                spectatorMode = false,
                osdSettings = osdSettings,
                fps = fps,
                generalSettings = generalSettings,
                onBack = onBack,
                onNavigateToGeneral = onNavigateToGeneral,
                onNavigateToNetwork = onNavigateToNetwork,
                onNavigateToFrequencies = onNavigateToFrequencies,
                onNavigateToOSD = onNavigateToOSD,
                onNavigateToControl = onNavigateToControl
            )
        }

        Text(
            text = stringResource(R.string.simulation_label),
            color = Color.White,
            fontWeight = FontWeight.Bold,
            fontSize = 12.sp,
            fontFamily = FontFamily.Monospace,
            modifier = Modifier
                .align(if (isLandscape) Alignment.BottomCenter else Alignment.TopCenter)
                .padding(if (isLandscape) 12.dp else 48.dp)
                .background(Color(0xCCB00020))
                .padding(horizontal = 8.dp, vertical = 2.dp)
        )
    }
}

/** Fills the surface with black, standing in for the decoder's output. */
private object BlackSurfaceCallback : SurfaceHolder.Callback {
    override fun surfaceCreated(holder: SurfaceHolder) {
        fill(holder)
    }

    override fun surfaceChanged(holder: SurfaceHolder, format: Int, width: Int, height: Int) {
        fill(holder)
    }

    override fun surfaceDestroyed(holder: SurfaceHolder) {}

    private fun fill(holder: SurfaceHolder) {
        val canvas = holder.lockCanvas() ?: return
        canvas.drawColor(AndroidColor.BLACK)
        holder.unlockCanvasAndPost(canvas)
    }
}

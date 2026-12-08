package com.v3xctrl.viewer.ui.widgets

import android.content.ActivityNotFoundException
import android.content.Context
import android.content.Intent
import android.net.Uri
import android.util.Log
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.size
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.SatelliteAlt
import androidx.compose.material3.Icon
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.v3xctrl.viewer.R
import com.v3xctrl.viewer.control.GpsFixType
import java.util.Locale

private const val TAG = "GpsWidget"

private val GpsGreen = Color(0xFF00FF00)
private val GpsOrange = Color(0xFFFFA500)
private val GpsRed = Color(0xFFFF0000)
private val GpsGrey = Color(0xFF888888)

/**
 * Fix colors as the desktop OSD draws them: red without a fix, orange while the
 * fix is partial, green from a 3D fix upwards.
 */
private fun fixColor(fixType: GpsFixType): Color = when (fixType) {
    GpsFixType.NO_HARDWARE -> GpsGrey
    GpsFixType.NO_FIX -> GpsRed
    GpsFixType.DEAD_RECKONING, GpsFixType.FIX_2D -> GpsOrange
    GpsFixType.FIX_3D, GpsFixType.GNSS_DEAD_RECKONING -> GpsGreen
}

private fun fixLabel(fixType: GpsFixType): String = when (fixType) {
    GpsFixType.NO_HARDWARE -> "NO GPS"
    GpsFixType.NO_FIX -> "NO FIX"
    GpsFixType.DEAD_RECKONING -> "DEAD REC"
    GpsFixType.FIX_2D -> "2D FIX"
    GpsFixType.FIX_3D -> "3D FIX"
    GpsFixType.GNSS_DEAD_RECKONING -> "GNSS+DR"
}

/**
 * Builds a geo URI with a query pin, so a map app marks the position instead of
 * only centering on it. Six decimals resolve to about 0.1 m.
 */
internal fun geoUri(latitude: Double, longitude: Double): String {
    val coordinates = String.format(Locale.US, "%.6f,%.6f", latitude, longitude)
    return "geo:$coordinates?q=$coordinates(V3XCTRL)"
}

/**
 * The position a map app can show, or null while the fix carries no coordinates.
 * A fix that reports exactly 0,0 has not resolved a position yet.
 */
private fun resolvePosition(fixType: GpsFixType, latitude: Double?, longitude: Double?): Pair<Double, Double>? {
    if (!fixType.hasPosition || latitude == null || longitude == null) {
        return null
    }

    if (latitude == 0.0 && longitude == 0.0) {
        return null
    }

    return latitude to longitude
}

private fun showOnMap(context: Context, latitude: Double, longitude: Double) {
    val intent = Intent(Intent.ACTION_VIEW, Uri.parse(geoUri(latitude, longitude)))

    try {
        context.startActivity(intent)
    } catch (error: ActivityNotFoundException) {
        Log.w(TAG, "No app installed that can show a location: ${error.message}")
    }
}

/**
 * GPS OSD widget. Shows a satellite icon colored by fix type, plus optional fix
 * status, satellite count and speed. Tapping it opens the streamer's position in
 * a map app while the fix reports one.
 */
@Composable
fun GpsWidget(
    fixType: GpsFixType,
    speedKmh: Double?,
    satellites: Int?,
    latitude: Double?,
    longitude: Double?,
    showIcon: Boolean = true,
    showFix: Boolean = false,
    showSatellites: Boolean = false,
    showSpeed: Boolean = true,
    modifier: Modifier = Modifier
) {
    // A streamer without GPS hardware reports NO_HARDWARE on every message, and a
    // permanently grey icon costs more screen than it tells the user.
    if (fixType == GpsFixType.NO_HARDWARE) {
        return
    }

    val hasText = showFix ||
        (showSatellites && satellites != null) ||
        (showSpeed && speedKmh != null)

    if (!showIcon && !hasText) {
        return
    }

    val context = LocalContext.current
    val position = resolvePosition(fixType, latitude, longitude)

    // The tap sits on the content rather than the container, so its ripple draws
    // above the container background.
    val contentModifier = if (position != null) {
        Modifier.clickable { showOnMap(context, position.first, position.second) }
    } else {
        Modifier
    }

    OSDWidgetContainer(modifier = modifier) {
        Column(modifier = contentModifier, horizontalAlignment = Alignment.Start) {
            if (showIcon) {
                Icon(
                    imageVector = Icons.Filled.SatelliteAlt,
                    contentDescription = stringResource(R.string.osd_gps_icon_description),
                    tint = fixColor(fixType),
                    modifier = Modifier.size(20.dp)
                )
            }

            if (showFix) {
                Text(
                    text = fixLabel(fixType),
                    color = fixColor(fixType),
                    fontWeight = FontWeight.Bold,
                    fontSize = 13.sp,
                    fontFamily = FontFamily.Monospace,
                    textAlign = TextAlign.Start
                )
            }

            if (showSatellites && satellites != null) {
                Text(
                    text = "$satellites SAT",
                    color = Color.White,
                    fontWeight = FontWeight.Bold,
                    fontSize = 13.sp,
                    fontFamily = FontFamily.Monospace,
                    textAlign = TextAlign.Start
                )
            }

            if (showSpeed && speedKmh != null) {
                Text(
                    text = "%.0f km/h".format(speedKmh),
                    color = Color.White,
                    fontWeight = FontWeight.Bold,
                    fontSize = 13.sp,
                    fontFamily = FontFamily.Monospace,
                    textAlign = TextAlign.Start
                )
            }
        }
    }
}

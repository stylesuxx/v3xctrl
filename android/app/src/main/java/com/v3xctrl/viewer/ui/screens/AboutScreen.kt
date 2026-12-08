package com.v3xctrl.viewer.ui.screens

import android.widget.Toast
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.ArrowBack
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Text
import androidx.compose.material3.TopAppBar
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.LocalUriHandler
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.unit.dp
import com.v3xctrl.viewer.BuildConfig
import com.v3xctrl.viewer.R
import com.v3xctrl.viewer.ui.DebugUnlockCounter
import com.v3xctrl.viewer.ui.DebugUnlockTap

/**
 * App version, project link and licenses. Tapping the version repeatedly
 * unlocks the debug menu.
 */
@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun AboutScreen(
    isDebugMenuUnlocked: Boolean,
    onUnlockDebugMenu: () -> Unit,
    onBack: () -> Unit,
    modifier: Modifier = Modifier
) {
    val context = LocalContext.current
    val uriHandler = LocalUriHandler.current
    val unlockCounter = remember { DebugUnlockCounter() }

    val unlockedMessage = stringResource(R.string.debug_unlock_done)
    val alreadyUnlockedMessage = stringResource(R.string.debug_unlock_already)

    // Android queues toasts and plays them one after another, so rapid taps
    // would build a backlog. Each message replaces the one on screen instead.
    val currentToast = remember { mutableStateOf<Toast?>(null) }

    fun showToast(message: String) {
        currentToast.value?.cancel()
        currentToast.value = Toast.makeText(context, message, Toast.LENGTH_SHORT).also { it.show() }
    }

    DisposableEffect(Unit) {
        onDispose { currentToast.value?.cancel() }
    }

    fun onVersionTapped() {
        if (isDebugMenuUnlocked) {
            showToast(alreadyUnlockedMessage)
            return
        }

        when (val tap = unlockCounter.tap(System.currentTimeMillis())) {
            DebugUnlockTap.Silent -> {}
            is DebugUnlockTap.Progress -> {
                showToast(
                    context.resources.getQuantityString(
                        R.plurals.debug_unlock_progress,
                        tap.remainingTaps,
                        tap.remainingTaps
                    )
                )
            }
            DebugUnlockTap.Unlocked -> {
                onUnlockDebugMenu()
                showToast(unlockedMessage)
            }
        }
    }

    val projectUrl = stringResource(R.string.about_project_url)
    val gstreamerUrl = stringResource(R.string.about_gstreamer_url)

    Scaffold(
        modifier = modifier.fillMaxSize(),
        topBar = {
            TopAppBar(
                title = { Text(stringResource(R.string.about_title)) },
                navigationIcon = {
                    IconButton(onClick = onBack) {
                        Icon(
                            Icons.AutoMirrored.Filled.ArrowBack,
                            contentDescription = stringResource(R.string.back)
                        )
                    }
                }
            )
        }
    ) { innerPadding ->
        Column(
            modifier = Modifier
                .fillMaxSize()
                .padding(innerPadding)
                .verticalScroll(rememberScrollState())
                .padding(16.dp)
        ) {
            Text(
                text = stringResource(R.string.app_name),
                style = MaterialTheme.typography.headlineMedium,
                modifier = Modifier.padding(bottom = 16.dp)
            )

            AboutRow(
                label = stringResource(R.string.about_version),
                value = BuildConfig.APP_VERSION,
                onClick = { onVersionTapped() }
            )
            AboutRow(
                label = stringResource(R.string.about_version_code),
                value = BuildConfig.VERSION_CODE.toString()
            )
            AboutRow(
                label = stringResource(R.string.about_project),
                value = projectUrl,
                onClick = { uriHandler.openUri(projectUrl) }
            )

            HorizontalDivider(modifier = Modifier.padding(vertical = 16.dp))

            Text(
                text = stringResource(R.string.about_licenses),
                style = MaterialTheme.typography.titleMedium,
                modifier = Modifier.padding(bottom = 8.dp)
            )
            Text(
                text = stringResource(R.string.about_gstreamer_license),
                style = MaterialTheme.typography.bodyMedium
            )
            Text(
                text = gstreamerUrl,
                style = MaterialTheme.typography.bodyMedium,
                color = MaterialTheme.colorScheme.primary,
                modifier = Modifier
                    .clickable { uriHandler.openUri(gstreamerUrl) }
                    .padding(vertical = 8.dp)
            )
        }
    }
}

@Composable
private fun AboutRow(
    label: String,
    value: String,
    onClick: (() -> Unit)? = null
) {
    val rowModifier = if (onClick != null) {
        Modifier.clickable(onClick = onClick)
    } else {
        Modifier
    }

    Column(
        modifier = rowModifier
            .fillMaxWidth()
            .padding(vertical = 12.dp)
    ) {
        Text(text = label, style = MaterialTheme.typography.bodyLarge)
        Text(
            text = value,
            style = MaterialTheme.typography.bodySmall,
            color = MaterialTheme.colorScheme.onSurfaceVariant
        )
    }
}

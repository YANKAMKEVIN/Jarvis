package com.jarvis.mobile.platform

import androidx.compose.runtime.Composable

/** True when the owner asked the system for less motion: decorative loops (the orb) then stay still. */
@Composable
expect fun rememberReducedMotion(): Boolean

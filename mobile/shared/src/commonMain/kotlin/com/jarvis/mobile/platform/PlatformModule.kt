package com.jarvis.mobile.platform

import org.koin.core.module.Module

/** What only the platform can give: encrypted storage and the phone's name. */
expect val platformModule: Module

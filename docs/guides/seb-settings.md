# Supported SEB settings

This reference lists the settings exposed by the website registry. Platform labels describe intended client support, not proof that every OS/client build was tested. Use [configuration guidance](../SEB.md) and practise on the actual devices.

Guided values are overridden by advanced values for the same key. Unknown/protected settings are refused. Settings lock after the first attempt; do not change a frozen profile locally.

## Protected settings

The platform generates and protects these values: `URLFilterEnable`, `URLFilterEnableContentFilter`, `URLFilterRules`, `allowDownUploads`, `allowDownloads`, `allowPreferencesWindow`, `allowUploads`, `allowUploadsiOS`, `browserWindowWebView`, `configKeySalt`, `enableJavaScript`, `enableSebBrowser`, `examKeySalt`, `hashedAdminPassword`, `hashedQuitPassword`, `originatorVersion`, `quitURL`, `removeBrowserProfile`, `removeLocalStorage`, `sebConfigPurpose`, `sebMode`, `sebServerFallback`, `sebServerURL`, `sendBrowserExamKey`, `startURL`, `startURLAppendQueryParameter`, `urlFilterRegex`.

## Editable settings

| Key and label | Type/default | Platforms | Bounds/options and explanation |
| --- | --- | --- | --- |
| `browserWindowAllowReload`: Allow reloading the exam | boolean; `true` | Windows, macOS, iOS/iPadOS |  |
| `allowBrowsingBackForward`: Allow back and forward navigation | boolean; `false` | Windows, macOS, iOS/iPadOS |  |
| `enablePrivateClipboard`: Keep the clipboard inside SEB | boolean; `true` | Windows, macOS | Turning this off changes clipboard isolation; it does not guarantee access to another app's clipboard. |
| `allowSpellCheck`: Allow spell checking | boolean; `false` | Windows, macOS, iOS/iPadOS |  |
| `allowAudioCapture`: Allow microphone access | boolean; `false` | Windows, macOS, iOS/iPadOS | The operating system may also require microphone permission. |
| `allowVideoCapture`: Allow camera access | boolean; `false` | Windows, macOS, iOS/iPadOS | Enables recovery QR scanning where supported. Also maps to camera capture on modern macOS/iPad clients. Operating-system permission and HTTPS are required. |
| `browserMediaCaptureCamera`: Modern Apple camera capture | boolean; `false` | macOS, iOS/iPadOS | Advanced override for modern Apple SEB clients; otherwise follows Allow camera access. |
| `browserMediaCaptureMicrophone`: Modern Apple microphone capture | boolean; `false` | macOS, iOS/iPadOS | Advanced override; otherwise follows Allow microphone access. |
| `showTaskBar`: Show the SEB taskbar | boolean; `true` | Windows, macOS, iOS/iPadOS |  |
| `showTime`: Show the clock | boolean; `true` | Windows, macOS, iOS/iPadOS |  |
| `showReloadButton`: Show the reload button | boolean; `false` | Windows, macOS, iOS/iPadOS |  |
| `allowedDisplaysMaxNumber`: Maximum connected displays | integer; `1` | Windows, macOS | Minimum: 1 Maximum: 3 |
| `allowQuit`: Allow supervisor-assisted quitting | boolean; `true` | Windows, macOS, iOS/iPadOS | The generated supervisor password is still required for manual quitting. |
| `quitURLConfirm`: Confirm before exiting after submission | boolean; `true` | Windows, macOS, iOS/iPadOS |  |
| `enableZoomPage`: Allow page zoom | boolean; `true` | Windows, macOS, iOS/iPadOS |  |
| `enableZoomText`: Allow text zoom | boolean; `true` | Windows, macOS, iOS/iPadOS |  |
| `allowDictionaryLookup`: Allow dictionary lookup | boolean; `false` | macOS, iOS/iPadOS |  |
| `allowDictation`: Allow dictation | boolean; `false` | macOS, iOS/iPadOS |  |
| `allowSiri`: Allow Siri | boolean; `false` | macOS, iOS/iPadOS |  |
| `allowAirPlay`: Allow AirPlay | boolean; `false` | macOS, iOS/iPadOS |  |
| `allowDisplayMirroring`: Allow display mirroring | boolean; `false` | Windows, macOS |  |
| `allowScreenSharing`: Allow screen sharing | boolean; `false` | Windows, macOS |  |
| `allowSwitchToApplications`: Allow switching to permitted applications | boolean; `false` | Windows, macOS |  |
| `enableRightMouse`: Enable the context menu | boolean; `false` | Windows, macOS |  |
| `enablePrintScreen`: Allow Print Screen | boolean; `false` | Windows |  |
| `allowVirtualMachine`: Allow virtual machines | boolean; `false` | Windows, macOS |  |
| `allowWlan`: Show Wi-Fi controls | boolean; `false` | Windows, macOS |  |
| `showInputLanguage`: Show keyboard language | boolean; `false` | Windows, macOS |  |
| `showMenuBar`: Show menu bar | boolean; `false` | macOS |  |
| `enableBrowserWindowToolbar`: Show browser toolbar | boolean; `false` | Windows, macOS, iOS/iPadOS |  |
| `newBrowserWindowAllowReload`: Allow reloading additional windows | boolean; `true` | Windows, macOS, iOS/iPadOS |  |
| `newBrowserWindowNavigation`: Allow navigation in additional windows | boolean; `false` | Windows, macOS, iOS/iPadOS |  |
| `blockPopUpWindows`: Block pop-up windows | boolean; `true` | Windows, macOS, iOS/iPadOS |  |
| `enableLogging`: Enable client logging | boolean; `true` | Windows, macOS, iOS/iPadOS |  |
| `createNewDesktop`: Create a separate exam desktop | boolean; `true` | Windows |  |
| `enableAltTab`: Allow Alt-Tab | boolean; `false` | Windows |  |
| `enableAltF4`: Allow Alt-F4 | boolean; `false` | Windows |  |
| `enableCtrlEsc`: Allow Ctrl-Esc | boolean; `false` | Windows |  |
| `enableEsc`: Allow Escape | boolean; `false` | Windows |  |
| `enableStartMenu`: Allow Start menu | boolean; `false` | Windows |  |
| `touchOptimized`: Optimize for touch | boolean; `false` | Windows |  |
| `forceAppFolderInstall`: Require installation in Applications | boolean; `true` | macOS |  |
| `allowedDisplayBuiltin`: Allow the built-in display | boolean; `true` | Windows, macOS |  |
| `browserWindowShowURL`: Show the page URL | integer; `0` | Windows, macOS, iOS/iPadOS | Values: [0, 1, 2, 3] 0 never, 1 on load errors, 2 before the page title, 3 always. |
| `logLevel`: Client log level | integer; `2` | Windows, macOS, iOS/iPadOS | Values: [0, 1, 2, 3, 4] 0 errors, 1 warnings, 2 information, 3 debug, 4 verbose. |
| `browserViewMode`: Browser window mode | integer; `0` | Windows, macOS, iOS/iPadOS | Values: [0, 1, 2] 0 window, 1 fullscreen, 2 touch mode. |
| `mainBrowserWindowPositioning`: Main window positioning | integer; `1` | Windows, macOS | Values: [0, 1, 2] |
| `mainBrowserWindowWidth`: Main window width | dimension; `"100%"` | Windows, macOS |  |
| `mainBrowserWindowHeight`: Main window height | dimension; `"100%"` | Windows, macOS |  |
| `newBrowserWindowByLinkWidth`: Additional window width | dimension; `"100%"` | Windows, macOS |  |
| `newBrowserWindowByLinkHeight`: Additional window height | dimension; `"100%"` | Windows, macOS |  |
| `taskBarHeight`: Taskbar height | integer; `40` | Windows | Minimum: 24 Maximum: 120 |
| `additionalResources`: Additional web resources | resources; `[]` | Windows | Array of {active, title, URL} objects. Web resources only; no embedded files or application deployment. |

## URLs, verification and defaults

Allowed/blocked URL patterns are delivery settings alongside the native settings. Automatic mode requires the generated Config Key; Strict also uses approved Browser Exam Keys. Supervisor exit credentials are generated separately and are not public settings. The settings-schema API returns current typed defaults, bounds and protected keys without credentials. See the [API reference](../API.md).

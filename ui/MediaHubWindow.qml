import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import QtQuick.Effects
import "."
import "components"

ApplicationWindow {
    id: mhWindow
    width: 1320
    height: 820
    minimumWidth: 420
    minimumHeight: 360
    visible: true
    title: "Find — Media Hub"
    flags: Qt.Window | Qt.FramelessWindowHint

    color: Theme.mhTransparent ? "transparent" : Theme.mhSolidBgBase

    LayoutMirroring.enabled: false
    LayoutMirroring.childrenInherit: true

    readonly property real s: Theme.mhScaleFactor
    readonly property int fontSmall: Math.round(11 * s)
    readonly property int fontNormal: Math.round(12.5 * s)
    readonly property int fontMedium: Math.round(14 * s)
    readonly property int fontLarge: Math.round(18 * s)

    readonly property bool isViewingEpisodeList: backend ? (backend.currentPath !== "mediahub://") : false
    readonly property bool isMovieLibraryFolder: backend ? (isViewingEpisodeList && backend.isMovieFolderView) : false
    property string activeMovieWorkPath: ""
    property string forwardMovieWorkPath: ""
    property var currentMovieSummary: ({})
    readonly property bool isViewingMoviePage: activeMovieWorkPath !== ""
    property string activeToastText: ""
    property var currentShowSummary: ({})
    property string activeMangaPosterDir: ""

    Connections {
        target: backend
        function onPickerCompleted(paths) {
            if (paths && paths.length > 0 && mhWindow.activeMangaPosterDir !== "") {
                var targetDir = mhWindow.activeMangaPosterDir
                mhWindow.activeMangaPosterDir = ""
                backend.setMangaCustomPoster(targetDir, paths[0])
            }
        }
    }

    readonly property string activeBackdropSource: {
        if (isViewingMoviePage && currentMovieSummary) {
            if (currentMovieSummary.backdrop && currentMovieSummary.backdrop !== "") {
                return "file://" + currentMovieSummary.backdrop
            }
            if (currentMovieSummary.poster && currentMovieSummary.poster !== "") {
                return "file://" + currentMovieSummary.poster
            }
        }
        if (isViewingEpisodeList && currentShowSummary) {
            if (currentShowSummary.backdrop && currentShowSummary.backdrop !== "") {
                return "file://" + currentShowSummary.backdrop
            }
            if (currentShowSummary.poster && currentShowSummary.poster !== "") {
                return "file://" + currentShowSummary.poster
            }
        }
        if (!isViewingEpisodeList && !isViewingMoviePage && backend && backend.mediaHubHomeBackdrop) {
            var lastBd = backend.lastWatchedBackdrop
            if (lastBd && lastBd !== "") {
                return "file://" + lastBd
            }
        }
        return ""
    }

    function openMoviePage(moviePath) {
        if (!backend || !moviePath) return
        forwardMovieWorkPath = ""
        activeMovieWorkPath = moviePath
        currentMovieSummary = backend.getMovieWorkSummary(moviePath)
    }

    function closeMoviePage() {
        activeMovieWorkPath = ""
        currentMovieSummary = ({})
    }

    function navigateBack() {
        if (mhWindow.isViewingMoviePage) {
            mhWindow.forwardMovieWorkPath = mhWindow.activeMovieWorkPath
            mhWindow.closeMoviePage()
        } else if (backend && backend.canGoBack) {
            mhWindow.forwardMovieWorkPath = ""
            backend.goBack()
        } else if (mhWindow.isViewingEpisodeList && backend) {
            backend.navigateTo("mediahub://")
        }
    }

    function navigateForward() {
        if (!mhWindow.isViewingMoviePage && mhWindow.forwardMovieWorkPath !== "") {
            var mp = mhWindow.forwardMovieWorkPath
            mhWindow.forwardMovieWorkPath = ""
            mhWindow.openMoviePage(mp)
        } else if (backend && backend.canGoForward) {
            backend.goForward()
        }
    }

    function refreshShowSummary() {
        if (backend && isViewingMoviePage) {
            currentMovieSummary = backend.getMovieWorkSummary(activeMovieWorkPath)
        }
        if (backend && isViewingEpisodeList) {
            currentShowSummary = backend.getFolderMediaSummary(backend.currentPath)
        } else {
            currentShowSummary = ({})
        }
    }

    Component.onCompleted: {
        if (backend) {
            if (backend.currentPath !== "mediahub://") {
                backend.navigateTo("mediahub://")
            } else if (backend.mediaHubSections.length === 0 && !backend.isLoadingMediaHub) {
                backend.refreshMediaHub()
            }
        }
    }

    Connections {
        target: backend
        function onCurrentPathChanged() {
            mhWindow.forwardMovieWorkPath = ""
            mhWindow.closeMoviePage()
            mhWindow.refreshShowSummary()
        }
        function onMediaLibraryStateChanged() {
            if (mhWindow.isViewingEpisodeList || mhWindow.isViewingMoviePage) {
                mhWindow.refreshShowSummary()
            }
        }
        function onSelectedItemChanged() {
            if (mhWindow.isViewingMoviePage && backend) {
                mhWindow.currentMovieSummary = backend.getMovieWorkSummary(mhWindow.activeMovieWorkPath)
            }
        }
        function onFolderMediaSummaryChanged(folderPath, summaryData) {
            if (mhWindow.isViewingEpisodeList && backend && folderPath === backend.currentPath) {
                mhWindow.currentShowSummary = summaryData
            }
        }
        function onToastMessage(msg) {
            mhWindow.activeToastText = msg
            toastTimer.restart()
        }
    }

    Timer {
        id: toastTimer
        interval: 3000
        repeat: false
        onTriggered: mhWindow.activeToastText = ""
    }

    // Keyboard Shortcuts (Including independent --mh zoom shortcuts)
    Shortcut {
        sequences: ["F", "F11"]
        context: Qt.WindowShortcut
        onActivated: {
            if (mhWindow.visibility === Window.FullScreen) {
                mhWindow.showNormal()
            } else {
                mhWindow.showFullScreen()
            }
        }
    }
    Shortcut {
        sequences: ["Ctrl+=", "Ctrl++"]
        context: Qt.WindowShortcut
        onActivated: if (backend) backend.setMediaHubScaleFactor(backend.mediaHubScaleFactor + 0.05)
    }
    Shortcut {
        sequence: "Ctrl+-"
        context: Qt.WindowShortcut
        onActivated: if (backend) backend.setMediaHubScaleFactor(backend.mediaHubScaleFactor - 0.05)
    }
    Shortcut {
        sequence: "Ctrl+0"
        context: Qt.WindowShortcut
        onActivated: if (backend) backend.setMediaHubScaleFactor(1.35)
    }
    Shortcut {
        sequence: "Escape"
        context: Qt.WindowShortcut
        onActivated: {
            if (mhWindow.isViewingMoviePage) {
                mhWindow.closeMoviePage()
            } else if (mhWindow.isViewingEpisodeList && backend) {
                backend.navigateTo("mediahub://")
            }
        }
    }
    Shortcut {
        sequence: "Backspace"
        context: Qt.WindowShortcut
        onActivated: mhWindow.navigateBack()
    }
    Shortcut {
        sequence: "Alt+Left"
        context: Qt.WindowShortcut
        onActivated: mhWindow.navigateBack()
    }
    Shortcut {
        sequence: "Alt+Right"
        context: Qt.WindowShortcut
        onActivated: mhWindow.navigateForward()
    }
    Shortcut {
        sequences: ["F5", "Ctrl+R"]
        context: Qt.WindowShortcut
        onActivated: {
            if (backend) backend.syncJellyfinAndRefresh()
            mhWindow.refreshShowSummary()
        }
    }
    Shortcut {
        sequence: "C"
        context: Qt.WindowShortcut
        onActivated: if (backend && backend.isMediaLibraryView) backend.toggleSubtitlesInMedia()
    }
    Shortcut {
        sequence: "Shift+A"
        context: Qt.WindowShortcut
        onActivated: if (backend) backend.toggleAnonymousMode()
    }

    SettingsDialog {
        id: mhSettingsDialog
        mediaOnlyMode: true
    }

    MouseArea {
        anchors.fill: parent
        acceptedButtons: Qt.BackButton | Qt.ForwardButton
        propagateComposedEvents: true
        onClicked: function(mouse) {
            var swapped = (typeof backend !== "undefined" && backend) ? Boolean(backend.swapMouseButtons) : false
            var isBack = swapped ? (mouse.button === Qt.ForwardButton) : (mouse.button === Qt.BackButton)
            if (isBack) {
                mhWindow.navigateBack()
                mouse.accepted = true
            } else if (mouse.button === Qt.ForwardButton || (swapped && mouse.button === Qt.BackButton)) {
                mhWindow.navigateForward()
                mouse.accepted = true
            }
        }
    }

    Rectangle {
        id: mhContainer
        anchors.fill: parent
        color: Theme.mhBgBase

        // Smooth Cross-Fading Ambient Cinematic Backdrop Layer (Higher Blur in Work Page + Home Backdrop Support)
        Item {
            id: backdropContainer
            anchors.fill: parent
            z: 0
            opacity: mhWindow.activeBackdropSource !== "" ? 1.0 : 0.0
            visible: opacity > 0.01
            Behavior on opacity { NumberAnimation { duration: 480; easing.type: Easing.InOutQuad } }

            property string currentSource: ""
            property bool frontActive: true

            onVisibleChanged: {
                if (visible && mhWindow.activeBackdropSource !== "") {
                    bgImgA.source = mhWindow.activeBackdropSource
                    currentSource = mhWindow.activeBackdropSource
                    frontActive = true
                }
            }

            Connections {
                target: mhWindow
                function onActiveBackdropSourceChanged() {
                    var nextSrc = mhWindow.activeBackdropSource
                    if (nextSrc === "" || nextSrc === backdropContainer.currentSource) return
                    backdropContainer.currentSource = nextSrc
                    if (backdropContainer.frontActive) {
                        bgImgB.source = nextSrc
                        backdropContainer.frontActive = false
                    } else {
                        bgImgA.source = nextSrc
                        backdropContainer.frontActive = true
                    }
                }
            }

            Item {
                id: rawBackdropStack
                anchors.fill: parent
                visible: false
                layer.enabled: true
                layer.smooth: true
                layer.textureSize: Qt.size(480, 270)

                Image {
                    id: bgImgA
                    anchors.fill: parent
                    fillMode: Image.PreserveAspectCrop
                    sourceSize.width: 480
                    sourceSize.height: 270
                    asynchronous: true
                    cache: false
                    smooth: true
                    opacity: (backdropContainer.frontActive && status === Image.Ready) ? 1.0 : 0.0
                    Behavior on opacity { NumberAnimation { duration: 550; easing.type: Easing.InOutCubic } }
                }

                Image {
                    id: bgImgB
                    anchors.fill: parent
                    fillMode: Image.PreserveAspectCrop
                    sourceSize.width: 480
                    sourceSize.height: 270
                    asynchronous: true
                    cache: false
                    smooth: true
                    opacity: (!backdropContainer.frontActive && status === Image.Ready) ? 1.0 : 0.0
                    Behavior on opacity { NumberAnimation { duration: 550; easing.type: Easing.InOutCubic } }
                }
            }

            MultiEffect {
                anchors.fill: rawBackdropStack
                source: rawBackdropStack
                blurEnabled: true
                // Deep cinematic blur on work/movie page, subtle ambient blur on home hub
                blur: (mhWindow.isViewingEpisodeList || mhWindow.isViewingMoviePage) ? 0.68 : 0.42
                blurMax: (mhWindow.isViewingEpisodeList || mhWindow.isViewingMoviePage) ? 36 : 24
                saturation: 0.95
                brightness: (mhWindow.isViewingEpisodeList || mhWindow.isViewingMoviePage) ? -0.14 : -0.22
                Behavior on blur { NumberAnimation { duration: 420; easing.type: Easing.OutCubic } }
            }

            Rectangle {
                anchors.fill: parent
                gradient: Gradient {
                    orientation: Gradient.Vertical
                    GradientStop {
                        position: 0.0
                        color: Theme.mhTransparent
                               ? Qt.rgba(Theme.mhSolidBgBase.r, Theme.mhSolidBgBase.g, Theme.mhSolidBgBase.b, 0.48)
                               : Qt.rgba(Theme.mhSolidBgBase.r, Theme.mhSolidBgBase.g, Theme.mhSolidBgBase.b, 0.58)
                    }
                    GradientStop {
                        position: 0.55
                        color: Theme.mhTransparent
                               ? Qt.rgba(Theme.mhSolidBgBase.r, Theme.mhSolidBgBase.g, Theme.mhSolidBgBase.b, 0.66)
                               : Qt.rgba(Theme.mhSolidBgBase.r, Theme.mhSolidBgBase.g, Theme.mhSolidBgBase.b, 0.78)
                    }
                    GradientStop {
                        position: 1.0
                        color: Theme.mhBgBase
                    }
                }
            }
        }

        // Floating Window Drag & Quick Visual Controls Bar
        Item {
            id: topWindowArea
            anchors.top: parent.top
            anchors.left: parent.left
            anchors.right: parent.right
            height: Math.round(52 * mhWindow.s)
            z: 100

            DragHandler {
                target: null
                onActiveChanged: if (active) mhWindow.startSystemMove()
            }

            // Floating Back Arrow (Top-Left, visible inside Movie Page or Episode List)
            Rectangle {
                id: backArrowBtn
                visible: mhWindow.isViewingMoviePage || mhWindow.isViewingEpisodeList
                anchors.left: parent.left
                anchors.leftMargin: Math.round(18 * mhWindow.s)
                anchors.verticalCenter: parent.verticalCenter
                width: Math.round(36 * mhWindow.s)
                height: Math.round(36 * mhWindow.s)
                radius: width / 2
                color: backArrowMouse.containsMouse ? Qt.rgba(Theme.mhAccent.r, Theme.mhAccent.g, Theme.mhAccent.b, 0.28) : "#3512121c"
                border.color: backArrowMouse.containsMouse ? Theme.mhAccent : "#35ffffff"
                border.width: 1

                Text {
                    anchors.centerIn: parent
                    text: "←"
                    color: backArrowMouse.containsMouse ? "#ffffff" : Theme.textPrimary
                    font.pixelSize: Math.round(18 * mhWindow.s)
                    font.bold: true
                }

                MouseArea {
                    id: backArrowMouse
                    anchors.fill: parent
                    hoverEnabled: true
                    cursorShape: Qt.PointingHandCursor
                    onClicked: mhWindow.navigateBack()
                }
            }

            // Top-Right Quick Visual Controls & Window Buttons
            RowLayout {
                anchors.right: parent.right
                anchors.rightMargin: Math.round(18 * mhWindow.s)
                anchors.verticalCenter: parent.verticalCenter
                spacing: Math.round(6 * mhWindow.s)

                // Quick Toggle: 3D GPU Cards
                Rectangle {
                    visible: mhWindow.width >= Math.round(680 * mhWindow.s)
                    height: Math.round(32 * mhWindow.s)
                    implicitWidth: fx3dTxt.implicitWidth + Math.round(18 * mhWindow.s)
                    radius: height / 2
                    readonly property bool isOn: backend ? backend.mediaHub3dCards : true
                    color: isOn ? Qt.rgba(Theme.mhAccent.r, Theme.mhAccent.g, Theme.mhAccent.b, 0.26) : "#2a12121c"
                    border.color: isOn ? Theme.mhAccent : "#30ffffff"
                    border.width: 1

                    Text {
                        id: fx3dTxt
                        anchors.centerIn: parent
                        text: "3D"
                        color: parent.isOn ? "#ffffff" : Theme.textSecondary
                        font.pixelSize: Math.round(10 * mhWindow.s)
                        font.bold: true
                    }
                    MouseArea {
                        anchors.fill: parent
                        cursorShape: Qt.PointingHandCursor
                        onClicked: if (backend) backend.setMediaHub3dCards(!backend.mediaHub3dCards)
                    }
                }

                // Quick Toggle: Home Last-Watched Backdrop
                Rectangle {
                    visible: mhWindow.width >= Math.round(740 * mhWindow.s)
                    height: Math.round(32 * mhWindow.s)
                    implicitWidth: bgToggleTxt.implicitWidth + Math.round(18 * mhWindow.s)
                    radius: height / 2
                    readonly property bool isOn: backend ? backend.mediaHubHomeBackdrop : true
                    color: isOn ? Qt.rgba(Theme.mhAccent.r, Theme.mhAccent.g, Theme.mhAccent.b, 0.26) : "#2a12121c"
                    border.color: isOn ? Theme.mhAccent : "#30ffffff"
                    border.width: 1

                    Text {
                        id: bgToggleTxt
                        anchors.centerIn: parent
                        text: "🖼️ BG"
                        color: parent.isOn ? "#ffffff" : Theme.textSecondary
                        font.pixelSize: Math.round(10 * mhWindow.s)
                        font.bold: true
                    }
                    MouseArea {
                        anchors.fill: parent
                        cursorShape: Qt.PointingHandCursor
                        onClicked: if (backend) backend.setMediaHubHomeBackdrop(!backend.mediaHubHomeBackdrop)
                    }
                }

                // Quick Toggle: Transparent Window (--mh independent)
                Rectangle {
                    visible: mhWindow.width >= Math.round(620 * mhWindow.s)
                    height: Math.round(32 * mhWindow.s)
                    implicitWidth: transToggleTxt.implicitWidth + Math.round(18 * mhWindow.s)
                    radius: height / 2
                    readonly property bool isOn: backend ? backend.mediaHubTransparentBlur : false
                    color: isOn ? Qt.rgba(Theme.mhAccent.r, Theme.mhAccent.g, Theme.mhAccent.b, 0.26) : "#2a12121c"
                    border.color: isOn ? Theme.mhAccent : "#30ffffff"
                    border.width: 1

                    Text {
                        id: transToggleTxt
                        anchors.centerIn: parent
                        text: "💧 Blur"
                        color: parent.isOn ? "#ffffff" : Theme.textSecondary
                        font.pixelSize: Math.round(10 * mhWindow.s)
                        font.bold: true
                    }
                    MouseArea {
                        anchors.fill: parent
                        cursorShape: Qt.PointingHandCursor
                        onClicked: if (backend) backend.setMediaHubTransparentBlur(!backend.mediaHubTransparentBlur)
                    }
                }

                // Quick Toggle: Anonymous Mode (🕶️)
                Rectangle {
                    width: Math.round(32 * mhWindow.s)
                    height: Math.round(32 * mhWindow.s)
                    radius: width / 2
                    readonly property bool isAnon: backend ? backend.anonymousMode : false
                    color: isAnon ? "#40f59e0b" : (mhAnonMouse.containsMouse ? Qt.rgba(Theme.mhAccent.r, Theme.mhAccent.g, Theme.mhAccent.b, 0.28) : "#2a12121c")
                    border.color: isAnon ? "#f59e0b" : (mhAnonMouse.containsMouse ? Theme.mhAccent : "#35ffffff")
                    border.width: 1

                    Text {
                        anchors.centerIn: parent
                        text: "🕶️"
                        font.pixelSize: Math.round(13 * mhWindow.s)
                        opacity: parent.isAnon ? 1.0 : 0.72
                    }

                    ToolTip.visible: mhAnonMouse.containsMouse
                    ToolTip.text: parent.isAnon ? "Anonymous Mode: ON (Shift+A)" : "Anonymous Mode: OFF (Shift+A)"

                    MouseArea {
                        id: mhAnonMouse
                        anchors.fill: parent
                        hoverEnabled: true
                        cursorShape: Qt.PointingHandCursor
                        onClicked: if (backend) backend.toggleAnonymousMode()
                    }
                }

                // Media Settings Icon-Only Button (⚙️)
                Rectangle {
                    width: Math.round(32 * mhWindow.s)
                    height: Math.round(32 * mhWindow.s)
                    radius: width / 2
                    color: mhSetMouse.containsMouse ? Qt.rgba(Theme.mhAccent.r, Theme.mhAccent.g, Theme.mhAccent.b, 0.28) : "#2a12121c"
                    border.color: mhSetMouse.containsMouse ? Theme.mhAccent : "#35ffffff"
                    border.width: 1

                    Text {
                        anchors.centerIn: parent
                        text: "⚙️"
                        font.pixelSize: Math.round(12.5 * mhWindow.s)
                    }

                    ToolTip.visible: mhSetMouse.containsMouse
                    ToolTip.text: "Media Settings"

                    MouseArea {
                        id: mhSetMouse
                        anchors.fill: parent
                        hoverEnabled: true
                        cursorShape: Qt.PointingHandCursor
                        onClicked: mhSettingsDialog.openMediaSettings()
                    }
                }

                // Maximize / Restore Button
                Rectangle {
                    width: Math.round(32 * mhWindow.s)
                    height: Math.round(32 * mhWindow.s)
                    radius: width / 2
                    color: maxMouse.containsMouse ? Qt.rgba(Theme.mhAccent.r, Theme.mhAccent.g, Theme.mhAccent.b, 0.28) : "#2a12121c"
                    border.color: maxMouse.containsMouse ? Theme.mhAccent : "#35ffffff"
                    border.width: 1

                    Text {
                        anchors.centerIn: parent
                        text: (mhWindow.visibility === Window.FullScreen || mhWindow.visibility === Window.Maximized) ? "❐" : "🗖"
                        color: maxMouse.containsMouse ? Theme.textPrimary : Theme.textSecondary
                        font.pixelSize: Math.round(11.5 * mhWindow.s)
                        font.bold: true
                    }

                    MouseArea {
                        id: maxMouse
                        anchors.fill: parent
                        hoverEnabled: true
                        cursorShape: Qt.PointingHandCursor
                        onClicked: {
                            if (mhWindow.visibility === Window.FullScreen || mhWindow.visibility === Window.Maximized) {
                                mhWindow.showNormal()
                            } else {
                                mhWindow.showMaximized()
                            }
                        }
                    }
                }

                // Close Button
                Rectangle {
                    width: Math.round(32 * mhWindow.s)
                    height: Math.round(32 * mhWindow.s)
                    radius: width / 2
                    color: closeMouse.containsMouse ? "#dc2626" : "#2a12121c"
                    border.color: closeMouse.containsMouse ? "#ef4444" : "#35ffffff"
                    border.width: 1

                    Text {
                        anchors.centerIn: parent
                        text: "✕"
                        color: closeMouse.containsMouse ? "#ffffff" : Theme.textSecondary
                        font.pixelSize: Math.round(11.5 * mhWindow.s)
                        font.bold: true
                    }

                    MouseArea {
                        id: closeMouse
                        anchors.fill: parent
                        hoverEnabled: true
                        cursorShape: Qt.PointingHandCursor
                        onClicked: mhWindow.close()
                    }
                }
            }
        }

        // Main Viewport Container
        Item {
            anchors.fill: parent
            anchors.topMargin: Math.round(48 * mhWindow.s)

            // =========================================================
            // 1. HUB CARDS VIEW (mediahub://)
            // =========================================================
            Flickable {
                id: hubFlick
                anchors.fill: parent
                visible: !mhWindow.isViewingEpisodeList && !mhWindow.isViewingMoviePage
                contentWidth: width
                contentHeight: hubCol.implicitHeight + Math.round(50 * mhWindow.s)
                clip: true
                boundsBehavior: Flickable.StopAtBounds

                ScrollBar.vertical: ScrollBar { policy: ScrollBar.AsNeeded }
                SmoothScroll {
                    target: hubFlick
                    orientation: Qt.Vertical
                    baseStep: 300.0
                    useMediaHubScale: true
                    velocityBoostMax: 1.85
                    animDuration: 165
                }

                ColumnLayout {
                    id: hubCol
                    width: hubFlick.width - Math.round(36 * mhWindow.s)
                    x: Math.round(18 * mhWindow.s)
                    spacing: Math.round(28 * mhWindow.s)

                    Repeater {
                        model: backend ? backend.mediaHubModel : null
                        delegate: ColumnLayout {
                            id: secRowLayout
                            Layout.fillWidth: true
                            spacing: Math.round(10 * mhWindow.s)

                            required property string section_id
                            required property string title
                            required property string subtitle
                            required property int item_count
                            required property var cards_model
                            required property bool has_movie_poster

                            readonly property bool isWideCardRow: secRowLayout.section_id === "continue_watching" || secRowLayout.section_id === "next_up"
                            readonly property bool expandRowForMoviePoster: secRowLayout.isWideCardRow && secRowLayout.has_movie_poster

                            RowLayout {
                                Layout.fillWidth: true
                                spacing: 10

                                Rectangle {
                                    width: Math.round(4 * mhWindow.s)
                                    height: Math.round(18 * mhWindow.s)
                                    radius: width / 2
                                    color: Theme.mhAccent
                                }

                                Text {
                                    text: secRowLayout.title
                                    color: Theme.textPrimary
                                    font.pixelSize: mhWindow.fontLarge
                                    font.bold: true
                                }

                                Rectangle {
                                    implicitWidth: countText.implicitWidth + 12
                                    implicitHeight: Math.round(20 * mhWindow.s)
                                    radius: height / 2
                                    color: Qt.rgba(Theme.mhAccent.r, Theme.mhAccent.g, Theme.mhAccent.b, 0.16)
                                    border.color: Qt.rgba(Theme.mhAccent.r, Theme.mhAccent.g, Theme.mhAccent.b, 0.45)
                                    Text {
                                        id: countText
                                        anchors.centerIn: parent
                                        text: String(secRowLayout.item_count)
                                        color: Theme.textPrimary
                                        font.pixelSize: Math.round(10 * mhWindow.s)
                                        font.bold: true
                                    }
                                }

                                Text {
                                    Layout.fillWidth: true
                                    text: secRowLayout.subtitle || ""
                                    color: Theme.textTertiary
                                    font.pixelSize: mhWindow.fontSmall
                                    elide: Text.ElideRight
                                }
                            }

                            ListView {
                                id: cardsHView
                                Layout.fillWidth: true
                                height: Math.round(((secRowLayout.isWideCardRow && !secRowLayout.expandRowForMoviePoster) ? 204 : 272) * mhWindow.s)
                                orientation: ListView.Horizontal
                                spacing: Math.round(18 * mhWindow.s)
                                clip: false
                                boundsBehavior: Flickable.StopAtBounds
                                cacheBuffer: Math.round(420 * mhWindow.s)
                                model: secRowLayout.cards_model
                                SmoothScroll {
                                    target: cardsHView
                                    orientation: Qt.Horizontal
                                    baseStep: 310.0
                                    useMediaHubScale: true
                                    velocityBoostMax: 1.75
                                    animDuration: 160
                                }

                                delegate: Item {
                                    id: cardItemContainer
                                    readonly property bool isPortraitCardInWideRow: secRowLayout.isWideCardRow && (Boolean(model.is_movie_item) || Boolean(model.is_manga_item))
                                    readonly property bool isWideCard: secRowLayout.isWideCardRow && !isPortraitCardInWideRow
                                    readonly property int cardW: Math.round((isWideCard ? 248 : 162) * mhWindow.s)
                                    readonly property int cardH: Math.round((isWideCard ? 194 : 262) * mhWindow.s)
                                    readonly property bool enable3d: backend ? backend.mediaHub3dCards : true
                                    readonly property bool isHovered: cardArea.containsMouse || showLinkArea.containsMouse || decAirMouse.containsMouse || incAirMouse.containsMouse

                                    width: cardW
                                    height: cardH
                                    anchors.verticalCenter: parent ? parent.verticalCenter : undefined
                                    z: isHovered ? 20 : 1

                                    Component.onCompleted: {
                                        if (!backend || !model.path || model.is_airing_card) return
                                        if (model.is_dir) {
                                            if ((!model.poster || model.poster === "") && (!model.folder_previews || model.folder_previews.length === 0)) {
                                                backend.requestFolderPreview(model.path)
                                            }
                                        } else if (!model.thumb || model.thumb === "") {
                                            backend.requestItemThumbnail(model.path)
                                        }
                                    }

                                    Item {
                                        id: tiltContainer
                                        anchors.fill: parent
                                        anchors.margins: Math.round(4 * mhWindow.s)

                                        property real tiltX: (cardItemContainer.enable3d && cardArea.containsMouse && height > 0)
                                                             ? (((cardArea.mouseY - height * 0.42) / (height * 0.5)) * -6.5)
                                                             : 0.0
                                        property real tiltY: (cardItemContainer.enable3d && cardArea.containsMouse && width > 0)
                                                             ? (((cardArea.mouseX - width * 0.5) / (width * 0.5)) * 6.5)
                                                             : 0.0

                                        Behavior on tiltX { NumberAnimation { duration: 150; easing.type: Easing.OutQuad } }
                                        Behavior on tiltY { NumberAnimation { duration: 150; easing.type: Easing.OutQuad } }

                                        scale: cardItemContainer.isHovered ? (cardItemContainer.enable3d ? 1.035 : 1.015) : 1.0
                                        Behavior on scale { NumberAnimation { duration: 180; easing.type: Easing.OutCubic } }

                                        transform: [
                                            Rotation {
                                                origin.x: tiltContainer.width / 2
                                                origin.y: tiltContainer.height * 0.42
                                                axis { x: 1; y: 0; z: 0 }
                                                angle: tiltContainer.tiltX
                                            },
                                            Rotation {
                                                origin.x: tiltContainer.width / 2
                                                origin.y: tiltContainer.height * 0.42
                                                axis { x: 0; y: 1; z: 0 }
                                                angle: tiltContainer.tiltY
                                            }
                                        ]

                                        MouseArea {
                                            id: cardArea
                                            anchors.fill: parent
                                            z: 0
                                            hoverEnabled: true
                                            acceptedButtons: Qt.LeftButton | Qt.RightButton
                                            cursorShape: Qt.PointingHandCursor
                                            onClicked: function(mouse) {
                                                if (mouse.button === Qt.RightButton) {
                                                    mhContext.targetPath = model.path || ""
                                                    mhContext.targetName = model.name || ""
                                                    mhContext.showPath = model.show_path || ""
                                                    mhContext.isDir = Boolean(model.is_dir)
                                                    mhContext.isAiringItem = Boolean(model.is_airing_card)
                                                    mhContext.airingId = model.airing_id || ""
                                                    mhContext.airingLinkedPath = model.linked_path || ""
                                                    mhContext.popupSafe(tiltContainer, mouse.x, mouse.y)
                                                } else {
                                                    if (model.is_dir) {
                                                        backend.setViewMode("details")
                                                        backend.navigateTo(model.path)
                                                    } else if (model.is_movie_item && !model.is_airing_card) {
                                                        mhWindow.openMoviePage(model.path)
                                                    } else {
                                                        backend.openEntry(model.path)
                                                    }
                                                }
                                            }
                                        }

                                        ColumnLayout {
                                            anchors.fill: parent
                                            spacing: Math.round(6 * mhWindow.s)
                                            z: 10

                                            // Artwork Box + GPU Shadow + Exact Matching Rounded Corners, Dimming & Hover Border
                                            Item {
                                                id: artWrapper
                                                Layout.fillWidth: true
                                                Layout.fillHeight: true

                                                readonly property int artRadius: Math.round(14 * mhWindow.s)

                                                // Lightweight Hover Glow (Only allocates GPU shadow when hovered, saving huge RAM/VRAM)
                                                Rectangle {
                                                    id: shadowSourceRect
                                                    anchors.fill: parent
                                                    radius: artWrapper.artRadius
                                                    color: "#000000"
                                                    visible: false
                                                }

                                                MultiEffect {
                                                    anchors.fill: shadowSourceRect
                                                    source: shadowSourceRect
                                                    visible: cardItemContainer.isHovered
                                                    shadowEnabled: cardItemContainer.isHovered
                                                    shadowColor: Qt.rgba(Theme.mhAccent.r, Theme.mhAccent.g, Theme.mhAccent.b, 0.42)
                                                    shadowBlur: 0.85
                                                    shadowVerticalOffset: Math.round(7 * mhWindow.s)
                                                    shadowHorizontalOffset: 0
                                                }

                                                // Main Clipped Artwork Container
                                                Rectangle {
                                                    id: mediaArtBox
                                                    anchors.fill: parent
                                                    radius: artWrapper.artRadius
                                                    color: Theme.mhBgCard

                                                    Rectangle {
                                                        id: cardArtMask
                                                        anchors.fill: parent
                                                        radius: artWrapper.artRadius
                                                        visible: false
                                                        layer.enabled: hubFlick.visible
                                                        layer.smooth: true
                                                    }

                                                    Item {
                                                        id: maskedArtContent
                                                        anchors.fill: parent
                                                        layer.enabled: hubFlick.visible
                                                        layer.smooth: true
                                                        layer.effect: MultiEffect {
                                                            maskEnabled: true
                                                            maskSource: cardArtMask
                                                            maskThresholdMin: 0.5
                                                            maskSpreadAtMin: 1.0
                                                        }

                                                        Image {
                                                            id: cardArt
                                                            anchors.fill: parent
                                                            visible: hubFlick.visible && model.art_source !== ""
                                                            source: visible ? model.art_source : ""
                                                            fillMode: Image.PreserveAspectCrop
                                                            sourceSize.width: Math.round(cardItemContainer.cardW * 1.5)
                                                            sourceSize.height: Math.round(cardItemContainer.cardH * 1.5)
                                                            asynchronous: true
                                                            cache: false
                                                            smooth: true
                                                            mipmap: true
                                                        }

                                                        Text {
                                                            anchors.centerIn: parent
                                                            visible: model.art_source === ""
                                                            text: model.is_dir ? "📺" : "🎬"
                                                            font.pixelSize: Math.round(36 * mhWindow.s)
                                                        }

                                                        // Subtle bottom vignette for progress bar readability
                                                        Rectangle {
                                                            visible: model.progress !== undefined && model.progress > 0.005
                                                            anchors.left: parent.left
                                                            anchors.right: parent.right
                                                            anchors.bottom: parent.bottom
                                                            height: Math.round(28 * mhWindow.s)
                                                            gradient: Gradient {
                                                                GradientStop { position: 0.0; color: "transparent" }
                                                                GradientStop { position: 1.0; color: "#aa000000" }
                                                            }
                                                        }

                                                        // Exact-fit Watched Dimming Overlay (Matches mask 100%)
                                                        Rectangle {
                                                            visible: model.is_watched === true || (model.progress !== undefined && model.progress >= 0.90)
                                                            anchors.fill: parent
                                                            color: "#b007080d"
                                                            z: 15

                                                            Rectangle {
                                                                anchors.centerIn: parent
                                                                implicitWidth: watchedLabelText.implicitWidth + Math.round(18 * mhWindow.s)
                                                                implicitHeight: Math.round(26 * mhWindow.s)
                                                                radius: Math.round(6 * mhWindow.s)
                                                                color: Qt.rgba(Theme.mhAccent.r, Theme.mhAccent.g, Theme.mhAccent.b, 0.24)
                                                                border.color: Theme.mhAccent
                                                                border.width: 1.3

                                                                Text {
                                                                    id: watchedLabelText
                                                                    anchors.centerIn: parent
                                                                    text: model.is_manga_item ? "READ" : "WATCHED"
                                                                    color: "#ffffff"
                                                                    font.pixelSize: Math.round(10 * mhWindow.s)
                                                                    font.bold: true
                                                                    font.letterSpacing: 2.0
                                                                }
                                                            }
                                                        }

                                                        // Top-Left Theme-Aware Badge
                                                        Rectangle {
                                                            visible: model.badge !== undefined && model.badge !== ""
                                                            anchors.left: parent.left
                                                            anchors.top: parent.top
                                                            anchors.margins: Math.round(7 * mhWindow.s)
                                                            implicitWidth: Math.min(parent.width - 14, bTxt.implicitWidth + Math.round(14 * mhWindow.s))
                                                            implicitHeight: Math.round(20 * mhWindow.s)
                                                            radius: height / 2
                                                            color: "#e60b0d14"
                                                            border.color: Qt.rgba(Theme.mhAccent.r, Theme.mhAccent.g, Theme.mhAccent.b, 0.7)
                                                            border.width: 1
                                                            z: 18

                                                            Text {
                                                                id: bTxt
                                                                anchors.centerIn: parent
                                                                width: parent.width - 10
                                                                text: model.badge || ""
                                                                color: Qt.lighter(Theme.mhAccent, 1.25)
                                                                font.pixelSize: Math.round(8.5 * mhWindow.s)
                                                                font.bold: true
                                                                elide: Text.ElideRight
                                                                horizontalAlignment: Text.AlignHCenter
                                                            }
                                                        }

                                                        // Top-Right NEW & HDR Badges Row
                                                        RowLayout {
                                                            anchors.right: parent.right
                                                            anchors.top: parent.top
                                                            anchors.margins: Math.round(7 * mhWindow.s)
                                                            spacing: 4
                                                            z: 18

                                                            Rectangle {
                                                                visible: model.is_new === true && !model.is_watched && !model.is_airing_card
                                                                implicitWidth: cardNewTxt.implicitWidth + 8
                                                                implicitHeight: Math.round(16 * mhWindow.s)
                                                                radius: Math.round(4 * mhWindow.s)
                                                                color: "#d9451a03"
                                                                border.color: "#f59e0b"
                                                                border.width: 1

                                                                Text {
                                                                    id: cardNewTxt
                                                                    anchors.centerIn: parent
                                                                    text: "NEW"
                                                                    color: "#fbbf24"
                                                                    font.pixelSize: Math.round(7.5 * mhWindow.s)
                                                                    font.bold: true
                                                                }
                                                            }

                                                            Rectangle {
                                                                visible: model.is_hdr === true
                                                                implicitWidth: cardHdrTxt.implicitWidth + 8
                                                                implicitHeight: Math.round(16 * mhWindow.s)
                                                                radius: Math.round(4 * mhWindow.s)
                                                                color: "#d91e293b"
                                                                border.color: "#e2e8f0"
                                                                border.width: 1

                                                                Text {
                                                                    id: cardHdrTxt
                                                                    anchors.centerIn: parent
                                                                    text: "HDR"
                                                                    color: "#f8fafc"
                                                                    font.pixelSize: Math.round(7.5 * mhWindow.s)
                                                                    font.bold: true
                                                                }
                                                            }
                                                        }

                                                        // Airing Quick +/- Controls on Hover
                                                        Rectangle {
                                                            visible: model.is_airing_card === true && cardItemContainer.isHovered
                                                            anchors.right: parent.right
                                                            anchors.bottom: parent.bottom
                                                            anchors.rightMargin: Math.round(7 * mhWindow.s)
                                                            anchors.bottomMargin: Math.round(14 * mhWindow.s)
                                                            z: 22
                                                            width: Math.round(68 * mhWindow.s)
                                                            height: Math.round(22 * mhWindow.s)
                                                            radius: height / 2
                                                            color: "#e60b0d14"
                                                            border.color: Theme.mhAccent
                                                            border.width: 1

                                                            RowLayout {
                                                                anchors.fill: parent
                                                                anchors.leftMargin: 2
                                                                anchors.rightMargin: 2
                                                                spacing: 0

                                                                Rectangle {
                                                                    Layout.fillWidth: true
                                                                    Layout.fillHeight: true
                                                                    radius: height / 2
                                                                    color: decAirMouse.containsMouse ? "#45f87171" : "transparent"
                                                                    Text {
                                                                        anchors.centerIn: parent
                                                                        text: "−"
                                                                        color: "#ffffff"
                                                                        font.pixelSize: Math.round(11 * mhWindow.s)
                                                                        font.bold: true
                                                                    }
                                                                    MouseArea {
                                                                        id: decAirMouse
                                                                        anchors.fill: parent
                                                                        hoverEnabled: true
                                                                        cursorShape: Qt.PointingHandCursor
                                                                        onClicked: if (backend) backend.adjustAiringEpisode(model.airing_id, -1)
                                                                    }
                                                                }

                                                                Text {
                                                                    text: String(model.local_watched_eps !== undefined ? model.local_watched_eps : 0)
                                                                    color: Theme.mhAccent
                                                                    font.pixelSize: Math.round(9.5 * mhWindow.s)
                                                                    font.bold: true
                                                                }

                                                                Rectangle {
                                                                    Layout.fillWidth: true
                                                                    Layout.fillHeight: true
                                                                    radius: height / 2
                                                                    color: incAirMouse.containsMouse ? Qt.rgba(Theme.mhAccent.r, Theme.mhAccent.g, Theme.mhAccent.b, 0.45) : "transparent"
                                                                    Text {
                                                                        anchors.centerIn: parent
                                                                        text: "+"
                                                                        color: "#ffffff"
                                                                        font.pixelSize: Math.round(11 * mhWindow.s)
                                                                        font.bold: true
                                                                    }
                                                                    MouseArea {
                                                                        id: incAirMouse
                                                                        anchors.fill: parent
                                                                        hoverEnabled: true
                                                                        cursorShape: Qt.PointingHandCursor
                                                                        onClicked: if (backend) backend.adjustAiringEpisode(model.airing_id, 1)
                                                                    }
                                                                }
                                                            }
                                                        }

                                                        // Theme-Colored Bottom Progress Bar
                                                        Rectangle {
                                                            visible: model.progress !== undefined && model.progress > 0.005
                                                            anchors.left: parent.left
                                                            anchors.right: parent.right
                                                            anchors.bottom: parent.bottom
                                                            anchors.margins: Math.round(7 * mhWindow.s)
                                                            height: Math.round(5 * mhWindow.s)
                                                            radius: height / 2
                                                            color: "#88000000"
                                                            clip: true
                                                            z: 18

                                                            Rectangle {
                                                                width: parent.width * Math.min(1.0, Math.max(0.0, model.progress || 0.0))
                                                                height: parent.height
                                                                radius: parent.radius
                                                                color: Theme.mhAccent
                                                            }
                                                        }
                                                    }

                                                    // Exact-Fit Hover Border Overlay (Matches mediaArtBox & dimming 100%)
                                                    Rectangle {
                                                        anchors.fill: parent
                                                        radius: artWrapper.artRadius
                                                        color: "transparent"
                                                        border.color: cardItemContainer.isHovered ? Theme.mhAccent : "#26ffffff"
                                                        border.width: cardItemContainer.isHovered ? 2.0 : 1.0
                                                        z: 25
                                                        Behavior on border.color { ColorAnimation { duration: 140 } }
                                                    }
                                                }
                                            }

                                            // Text Info Container (Headline + Text-Only Hover Subtitle Link)
                                            ColumnLayout {
                                                Layout.fillWidth: true
                                                spacing: 2

                                                Text {
                                                    Layout.fillWidth: true
                                                    text: model.display_title || model.name
                                                    color: cardArea.containsMouse ? Qt.lighter(Theme.mhAccent, 1.35) : Theme.textPrimary
                                                    font.pixelSize: mhWindow.fontSmall
                                                    font.bold: true
                                                    horizontalAlignment: Text.AlignHCenter
                                                    elide: Text.ElideRight
                                                    Behavior on color { ColorAnimation { duration: 120 } }
                                                }

                                                Item {
                                                    Layout.fillWidth: true
                                                    implicitHeight: showLinkText.implicitHeight + Math.round(2 * mhWindow.s)
                                                    readonly property bool hasShowLink: !model.is_airing_card && model.show_path !== undefined && model.show_path !== ""

                                                    Text {
                                                        id: showLinkText
                                                        anchors.centerIn: parent
                                                        width: Math.min(parent.width, implicitWidth)
                                                        text: model.subtitle || ""
                                                        color: model.is_airing_card
                                                               ? (model.is_going_tight ? "#34d399" : "#fbbf24")
                                                               : (showLinkArea.containsMouse && parent.hasShowLink ? Theme.mhAccent : Theme.textSecondary)
                                                        font.pixelSize: Math.round(9.5 * mhWindow.s)
                                                        font.bold: Boolean(model.is_airing_card) || (showLinkArea.containsMouse && parent.hasShowLink)
                                                        font.underline: showLinkArea.containsMouse && parent.hasShowLink
                                                        horizontalAlignment: Text.AlignHCenter
                                                        elide: Text.ElideMiddle
                                                        Behavior on color { ColorAnimation { duration: 120 } }
                                                    }

                                                    MouseArea {
                                                        id: showLinkArea
                                                        anchors.centerIn: showLinkText
                                                        width: Math.max(Math.round(40 * mhWindow.s), Math.min(parent.width, showLinkText.implicitWidth + 12))
                                                        height: parent.height
                                                        enabled: parent.hasShowLink
                                                        hoverEnabled: parent.hasShowLink
                                                        acceptedButtons: Qt.LeftButton
                                                        cursorShape: parent.hasShowLink ? Qt.PointingHandCursor : Qt.ArrowCursor
                                                        onClicked: function(mouse) {
                                                            mouse.accepted = true
                                                            if (backend && model.show_path) {
                                                                if (model.is_movie_item && !model.is_dir && !model.is_airing_card) {
                                                                    mhWindow.openMoviePage(model.path)
                                                                } else {
                                                                    backend.setViewMode("details")
                                                                    backend.navigateTo(model.show_path)
                                                                }
                                                            }
                                                        }
                                                    }
                                                }
                                            }
                                        }
                                    }
                                }
                            }
                        }
                    }
                }
            }

            // =========================================================
            // 1B. DEDICATED CINEMATIC MOVIE WORK PAGE
            // =========================================================
            Flickable {
                id: moviePageFlick
                anchors.fill: parent
                visible: mhWindow.isViewingMoviePage
                contentWidth: width
                contentHeight: Math.max(height, movieHeroLayout.implicitHeight + Math.round(48 * mhWindow.s))
                clip: true
                boundsBehavior: Flickable.StopAtBounds

                SmoothScroll {
                    target: moviePageFlick
                    orientation: Qt.Vertical
                    baseStep: 260.0
                    useMediaHubScale: true
                    velocityBoostMax: 1.65
                    animDuration: 160
                }

                Rectangle {
                    id: moviePageCard
                    width: Math.min(Math.round(1080 * mhWindow.s), parent.width - Math.round(32 * mhWindow.s))
                    implicitHeight: movieHeroLayout.implicitHeight + Math.round(40 * mhWindow.s)
                    anchors.horizontalCenter: parent.horizontalCenter
                    y: Math.max(Math.round(12 * mhWindow.s), (parent.height - implicitHeight) / 2)
                    radius: Math.round(16 * mhWindow.s)
                    color: "#3812141e"
                    border.color: Qt.rgba(Theme.mhAccent.r, Theme.mhAccent.g, Theme.mhAccent.b, 0.35)
                    border.width: 1

                    RowLayout {
                        id: movieHeroLayout
                        anchors.fill: parent
                        anchors.margins: Math.round(20 * mhWindow.s)
                        spacing: Math.round(24 * mhWindow.s)

                        // Large Vertical Movie Poster
                        Rectangle {
                            id: movieHeroPosterBox
                            Layout.preferredWidth: Math.round((mhWindow.width < 720 * mhWindow.s ? 140 : 215) * mhWindow.s)
                            Layout.preferredHeight: Math.round((mhWindow.width < 720 * mhWindow.s ? 205 : 315) * mhWindow.s)
                            Layout.alignment: Qt.AlignTop
                            radius: Math.round(14 * mhWindow.s)
                            color: Theme.mhBgCard
                            border.color: Theme.mhAccent
                            border.width: 1.2
                            clip: true

                            readonly property string posterSrc: {
                                if (!mhWindow.currentMovieSummary) return ""
                                if (mhWindow.currentMovieSummary.poster && mhWindow.currentMovieSummary.poster !== "") {
                                    return "file://" + mhWindow.currentMovieSummary.poster
                                }
                                if (mhWindow.currentMovieSummary.thumb && mhWindow.currentMovieSummary.thumb !== "") {
                                    return "file://" + mhWindow.currentMovieSummary.thumb
                                }
                                return ""
                            }

                            Image {
                                anchors.fill: parent
                                visible: parent.posterSrc !== ""
                                source: parent.posterSrc
                                fillMode: Image.PreserveAspectCrop
                                asynchronous: true
                                cache: false
                                smooth: true
                                mipmap: true
                            }

                            Text {
                                anchors.centerIn: parent
                                visible: parent.posterSrc === ""
                                text: "🎬"
                                font.pixelSize: Math.round(52 * mhWindow.s)
                            }

                            MouseArea {
                                anchors.fill: parent
                                acceptedButtons: Qt.RightButton
                                onClicked: function(mouse) {
                                    if (!mhWindow.activeMovieWorkPath) return
                                    mhContext.targetPath = mhWindow.activeMovieWorkPath
                                    mhContext.targetName = (mhWindow.currentMovieSummary && mhWindow.currentMovieSummary.title) ? mhWindow.currentMovieSummary.title : "Movie"
                                    mhContext.showPath = ""
                                    mhContext.isDir = false
                                    mhContext.isAiringItem = false
                                    mhContext.popupSafe(movieHeroPosterBox, mouse.x, mouse.y)
                                }
                            }
                        }

                        // Movie Details, Badges, Synopsis & Play Actions
                        ColumnLayout {
                            Layout.fillWidth: true
                            Layout.alignment: Qt.AlignVCenter
                            spacing: Math.round(10 * mhWindow.s)

                            Flow {
                                Layout.fillWidth: true
                                spacing: 8

                                Rectangle {
                                    implicitWidth: movBadgeTxt.implicitWidth + 12
                                    implicitHeight: Math.round(22 * mhWindow.s)
                                    radius: height / 2
                                    color: Qt.rgba(Theme.mhAccent.r, Theme.mhAccent.g, Theme.mhAccent.b, 0.25)
                                    border.color: Theme.mhAccent
                                    Text {
                                        id: movBadgeTxt
                                        anchors.centerIn: parent
                                        text: "FEATURE FILM"
                                        color: "#ffffff"
                                        font.pixelSize: Math.round(9 * mhWindow.s)
                                        font.bold: true
                                        font.letterSpacing: 1.2
                                    }
                                }

                                Rectangle {
                                    visible: Boolean(mhWindow.currentMovieSummary && mhWindow.currentMovieSummary.is_hdr)
                                    implicitWidth: movHdrTxt.implicitWidth + 12
                                    implicitHeight: Math.round(22 * mhWindow.s)
                                    radius: Math.round(4 * mhWindow.s)
                                    color: "#33fbbf24"
                                    border.color: "#fbbf24"
                                    Text {
                                        id: movHdrTxt
                                        anchors.centerIn: parent
                                        text: "HDR10 / Dolby Vision"
                                        color: "#fde68a"
                                        font.pixelSize: Math.round(9 * mhWindow.s)
                                        font.bold: true
                                    }
                                }

                                Rectangle {
                                    visible: Boolean(mhWindow.currentMovieSummary && mhWindow.currentMovieSummary.watched)
                                    implicitWidth: movWatchedTxt.implicitWidth + 12
                                    implicitHeight: Math.round(22 * mhWindow.s)
                                    radius: height / 2
                                    color: Qt.rgba(Theme.mhAccent.r, Theme.mhAccent.g, Theme.mhAccent.b, 0.25)
                                    border.color: Theme.mhAccent
                                    Text {
                                        id: movWatchedTxt
                                        anchors.centerIn: parent
                                        text: "✓ WATCHED"
                                        color: "#ffffff"
                                        font.pixelSize: Math.round(9 * mhWindow.s)
                                        font.bold: true
                                    }
                                }
                            }

                            Text {
                                Layout.fillWidth: true
                                text: (mhWindow.currentMovieSummary && mhWindow.currentMovieSummary.title) ? mhWindow.currentMovieSummary.title : "Movie"
                                color: Theme.textPrimary
                                font.pixelSize: Math.round(24 * mhWindow.s)
                                font.bold: true
                                wrapMode: Text.WordWrap
                            }

                            Flow {
                                Layout.fillWidth: true
                                spacing: 10

                                Text {
                                    visible: Boolean(mhWindow.currentMovieSummary && mhWindow.currentMovieSummary.year)
                                    text: "📅 " + (mhWindow.currentMovieSummary.year || "")
                                    color: Theme.textPrimary
                                    font.pixelSize: mhWindow.fontNormal
                                    font.bold: true
                                }
                                Text {
                                    visible: Boolean(mhWindow.currentMovieSummary && mhWindow.currentMovieSummary.rating)
                                    text: "⭐ " + (mhWindow.currentMovieSummary.rating || "")
                                    color: "#fbbf24"
                                    font.pixelSize: mhWindow.fontNormal
                                    font.bold: true
                                }
                                Text {
                                    text: "⏱ " + ((mhWindow.currentMovieSummary && mhWindow.currentMovieSummary.duration_str) ? mhWindow.currentMovieSummary.duration_str : "Movie")
                                    color: Theme.textSecondary
                                    font.pixelSize: mhWindow.fontNormal
                                    font.bold: true
                                }
                                Text {
                                    text: "💾 " + ((mhWindow.currentMovieSummary && mhWindow.currentMovieSummary.size) ? mhWindow.currentMovieSummary.size : "-")
                                    color: Theme.textSecondary
                                    font.pixelSize: mhWindow.fontNormal
                                    font.bold: true
                                }
                                Text {
                                    visible: Boolean(mhWindow.currentMovieSummary && mhWindow.currentMovieSummary.resolution && mhWindow.currentMovieSummary.resolution !== "N/A")
                                    text: "🖥 " + (mhWindow.currentMovieSummary.resolution || "") + (mhWindow.currentMovieSummary.codec ? (" • " + mhWindow.currentMovieSummary.codec) : "")
                                    color: Theme.mhAccent
                                    font.pixelSize: mhWindow.fontNormal
                                    font.bold: true
                                }
                            }

                            ColumnLayout {
                                visible: Boolean(mhWindow.currentMovieSummary && mhWindow.currentMovieSummary.progress > 0.005)
                                Layout.fillWidth: true
                                spacing: 4

                                Rectangle {
                                    Layout.fillWidth: true
                                    height: Math.round(6 * mhWindow.s)
                                    radius: height / 2
                                    color: "#33ffffff"
                                    clip: true

                                    Rectangle {
                                        width: parent.width * Math.min(1.0, Math.max(0.0, (mhWindow.currentMovieSummary ? mhWindow.currentMovieSummary.progress : 0.0)))
                                        height: parent.height
                                        radius: parent.radius
                                        color: Theme.mhAccent
                                    }
                                }
                            }

                            Text {
                                Layout.fillWidth: true
                                text: (mhWindow.currentMovieSummary && mhWindow.currentMovieSummary.overview)
                                      ? mhWindow.currentMovieSummary.overview
                                      : "Local movie file ready for direct playback in MPV."
                                color: Theme.textSecondary
                                font.pixelSize: mhWindow.fontNormal
                                wrapMode: Text.WordWrap
                                maximumLineCount: 4
                                elide: Text.ElideRight
                            }

                            Text {
                                Layout.fillWidth: true
                                text: (mhWindow.currentMovieSummary && mhWindow.currentMovieSummary.filename) ? ("File: " + mhWindow.currentMovieSummary.filename) : ""
                                color: Theme.textTertiary
                                font.family: "monospace"
                                font.pixelSize: mhWindow.fontSmall
                                elide: Text.ElideMiddle
                            }

                            // Responsive Action Buttons Flow (Works seamlessly in half-screen 16:9 Hyprland split)
                            Flow {
                                Layout.fillWidth: true
                                Layout.topMargin: 4
                                spacing: Math.round(10 * mhWindow.s)

                                Rectangle {
                                    implicitWidth: playMovRow.implicitWidth + Math.round(28 * mhWindow.s)
                                    height: Math.round(38 * mhWindow.s)
                                    radius: height / 2
                                    color: playMovieHeroMouse.containsMouse ? Qt.lighter(Theme.mhAccent, 1.15) : Theme.mhAccent
                                    border.color: "#ffffff"
                                    border.width: 1

                                    RowLayout {
                                        id: playMovRow
                                        anchors.centerIn: parent
                                        spacing: 8
                                        Text { text: "▶"; color: "#ffffff"; font.pixelSize: mhWindow.fontMedium; font.bold: true }
                                        Text {
                                            text: (mhWindow.currentMovieSummary && mhWindow.currentMovieSummary.is_resumable)
                                                  ? ("Resume (" + mhWindow.currentMovieSummary.resume_time_str + ")")
                                                  : "Play Movie"
                                            color: "#ffffff"
                                            font.pixelSize: mhWindow.fontNormal
                                            font.bold: true
                                        }
                                    }

                                    MouseArea {
                                        id: playMovieHeroMouse
                                        anchors.fill: parent
                                        hoverEnabled: true
                                        cursorShape: Qt.PointingHandCursor
                                        onClicked: if (backend && mhWindow.activeMovieWorkPath) backend.openEntry(mhWindow.activeMovieWorkPath)
                                    }
                                }

                                Rectangle {
                                    implicitWidth: hdrMovRow.implicitWidth + Math.round(24 * mhWindow.s)
                                    height: Math.round(38 * mhWindow.s)
                                    radius: height / 2
                                    color: hdrMovieMouse.containsMouse ? "#35fbbf24" : "#221c1c28"
                                    border.color: "#fbbf24"
                                    border.width: 1

                                    RowLayout {
                                        id: hdrMovRow
                                        anchors.centerIn: parent
                                        spacing: 6
                                        Text { text: "🔆"; font.pixelSize: mhWindow.fontSmall }
                                        Text {
                                            text: "MPV HDR"
                                            color: "#fde68a"
                                            font.pixelSize: mhWindow.fontSmall
                                            font.bold: true
                                        }
                                    }

                                    MouseArea {
                                        id: hdrMovieMouse
                                        anchors.fill: parent
                                        hoverEnabled: true
                                        cursorShape: Qt.PointingHandCursor
                                        onClicked: if (backend && mhWindow.activeMovieWorkPath) backend.openInMpvCustom(mhWindow.activeMovieWorkPath, true)
                                    }
                                }

                                Rectangle {
                                    implicitWidth: syncMovRow.implicitWidth + Math.round(24 * mhWindow.s)
                                    height: Math.round(38 * mhWindow.s)
                                    radius: height / 2
                                    color: syncMovieMouse.containsMouse ? Qt.rgba(Theme.mhAccent.r, Theme.mhAccent.g, Theme.mhAccent.b, 0.35) : "#221c1c28"
                                    border.color: Theme.mhAccent
                                    border.width: 1

                                    RowLayout {
                                        id: syncMovRow
                                        anchors.centerIn: parent
                                        spacing: 6
                                        Text { text: "🔄"; font.pixelSize: mhWindow.fontSmall }
                                        Text {
                                            text: "Syncplay"
                                            color: Theme.textPrimary
                                            font.pixelSize: mhWindow.fontSmall
                                            font.bold: true
                                        }
                                    }

                                    MouseArea {
                                        id: syncMovieMouse
                                        anchors.fill: parent
                                        hoverEnabled: true
                                        cursorShape: Qt.PointingHandCursor
                                        onClicked: if (backend && mhWindow.activeMovieWorkPath) backend.launchInSyncplay(mhWindow.activeMovieWorkPath, -1)
                                    }
                                }

                                Rectangle {
                                    implicitWidth: watchMovRow.implicitWidth + Math.round(24 * mhWindow.s)
                                    height: Math.round(38 * mhWindow.s)
                                    radius: height / 2
                                    color: toggleWatchedMovMouse.containsMouse ? Qt.rgba(Theme.mhAccent.r, Theme.mhAccent.g, Theme.mhAccent.b, 0.28) : "#221c1c28"
                                    border.color: Theme.mhAccent
                                    border.width: 1

                                    RowLayout {
                                        id: watchMovRow
                                        anchors.centerIn: parent
                                        spacing: 6
                                        Text {
                                            text: (mhWindow.currentMovieSummary && mhWindow.currentMovieSummary.watched) ? "↺ Unwatched" : "✓ Mark Watched"
                                            color: Theme.textPrimary
                                            font.pixelSize: mhWindow.fontSmall
                                            font.bold: true
                                        }
                                    }

                                    MouseArea {
                                        id: toggleWatchedMovMouse
                                        anchors.fill: parent
                                        hoverEnabled: true
                                        cursorShape: Qt.PointingHandCursor
                                        onClicked: {
                                            if (backend && mhWindow.activeMovieWorkPath) {
                                                var curW = Boolean(mhWindow.currentMovieSummary && mhWindow.currentMovieSummary.watched)
                                                backend.markMediaWatched(mhWindow.activeMovieWorkPath, !curW)
                                                mhWindow.currentMovieSummary = backend.getMovieWorkSummary(mhWindow.activeMovieWorkPath)
                                            }
                                        }
                                    }
                                }

                                Rectangle {
                                    implicitWidth: openFindMovRow.implicitWidth + Math.round(24 * mhWindow.s)
                                    height: Math.round(38 * mhWindow.s)
                                    radius: height / 2
                                    color: openFindMovMouse.containsMouse ? "#45222230" : "#221c1c28"
                                    border.color: Theme.borderDim
                                    border.width: 1

                                    RowLayout {
                                        id: openFindMovRow
                                        anchors.centerIn: parent
                                        spacing: 6
                                        Text { text: "📂"; font.pixelSize: mhWindow.fontSmall }
                                        Text {
                                            text: "Open in Find"
                                            color: Theme.textPrimary
                                            font.pixelSize: mhWindow.fontSmall
                                            font.bold: true
                                        }
                                    }

                                    MouseArea {
                                        id: openFindMovMouse
                                        anchors.fill: parent
                                        hoverEnabled: true
                                        cursorShape: Qt.PointingHandCursor
                                        onClicked: if (backend && mhWindow.activeMovieWorkPath) backend.openInFindInstance(mhWindow.activeMovieWorkPath)
                                    }
                                }
                            }
                        }
                    }
                }
            }

            // =========================================================
            // 2. SHOW DETAILS & EPISODES LIST VIEW (OR MOVIES FOLDER GRID)
            // =========================================================
            ColumnLayout {
                anchors.fill: parent
                visible: mhWindow.isViewingEpisodeList && !mhWindow.isViewingMoviePage
                spacing: 0

                // MOVIES LIBRARY HEADER (Treats each Movie as an independent entity rather than an episode)
                Rectangle {
                    visible: mhWindow.isMovieLibraryFolder
                    Layout.fillWidth: true
                    implicitHeight: Math.round(52 * mhWindow.s)
                    color: "#2812141e"

                    RowLayout {
                        anchors.fill: parent
                        anchors.leftMargin: Math.round(18 * mhWindow.s)
                        anchors.rightMargin: Math.round(18 * mhWindow.s)
                        spacing: 10

                        Text {
                            text: "🎬  " + ((backend && backend.breadcrumbs && backend.breadcrumbs.length > 0)
                                           ? backend.breadcrumbs[backend.breadcrumbs.length - 1].name
                                           : "Movies")
                            color: Theme.textPrimary
                            font.pixelSize: Math.round(18 * mhWindow.s)
                            font.bold: true
                            Layout.fillWidth: true
                            elide: Text.ElideRight
                        }

                        Rectangle {
                            implicitHeight: Math.round(32 * mhWindow.s)
                            implicitWidth: openMoviesFindLbl.implicitWidth + Math.round(22 * mhWindow.s)
                            radius: height / 2
                            color: openMoviesFindMouse.containsMouse ? Qt.rgba(Theme.mhAccent.r, Theme.mhAccent.g, Theme.mhAccent.b, 0.25) : "#221c1c28"
                            border.color: openMoviesFindMouse.containsMouse ? Theme.mhAccent : Theme.borderDim
                            border.width: 1

                            Text {
                                id: openMoviesFindLbl
                                anchors.centerIn: parent
                                text: "📂 Open in Find"
                                color: Theme.textPrimary
                                font.bold: true
                                font.pixelSize: mhWindow.fontSmall
                            }
                            MouseArea {
                                id: openMoviesFindMouse
                                anchors.fill: parent
                                hoverEnabled: true
                                cursorShape: Qt.PointingHandCursor
                                onClicked: if (backend) backend.openInFindInstance(backend.currentPath)
                            }
                        }
                    }

                    Rectangle {
                        anchors.bottom: parent.bottom
                        width: parent.width
                        height: 1
                        color: Qt.rgba(Theme.mhAccent.r, Theme.mhAccent.g, Theme.mhAccent.b, 0.28)
                    }
                }

                // ADAPTIVE HEADER BANNER (Optimized for 16:9 Half-Screen Split in Hyprland so nothing clips!)
                Rectangle {
                    id: showHeaderBanner
                    visible: !mhWindow.isMovieLibraryFolder
                    Layout.fillWidth: true

                    // Threshold tuned so half of 1920x1080 or 2560x1440 uses inline Flow buttons cleanly
                    readonly property int layoutMode: mhWindow.width >= Math.round(1040 * mhWindow.s)
                                                      ? 0
                                                      : (mhWindow.width >= Math.round(520 * mhWindow.s) ? 1 : 2)

                    implicitHeight: headerMainLayout.implicitHeight + Math.round(22 * mhWindow.s)
                    color: "#2812141e"
                    clip: true

                    Rectangle {
                        anchors.bottom: parent.bottom
                        width: parent.width
                        height: 1
                        color: Qt.rgba(Theme.mhAccent.r, Theme.mhAccent.g, Theme.mhAccent.b, 0.28)
                    }

                    component ShowResumePill: Rectangle {
                        id: resumePillComponent
                        implicitHeight: Math.round(36 * mhWindow.s)
                        implicitWidth: Math.max(Math.round(155 * mhWindow.s), pillInnerRow.implicitWidth + Math.round(24 * mhWindow.s))
                        radius: Math.round(height / 2)
                        color: "#272733"
                        border.color: "#ffffff"
                        border.width: 1.2
                        clip: true

                        readonly property var resData: (mhWindow.currentShowSummary && mhWindow.currentShowSummary.resume) ? mhWindow.currentShowSummary.resume : ({})
                        readonly property bool hasResumeProgress: resData.is_resumable === true
                        readonly property real fillRatio: Math.min(1.0, Math.max(0.0, resData.ratio || 0.0))

                        Rectangle {
                            anchors.fill: parent
                            radius: parent.radius
                            color: "#222430"
                        }

                        Item {
                            anchors.left: parent.left
                            anchors.top: parent.top
                            anchors.bottom: parent.bottom
                            width: resumePillComponent.hasResumeProgress
                                   ? Math.max(0, parent.width * resumePillComponent.fillRatio)
                                   : parent.width
                            clip: true

                            Rectangle {
                                width: resumePillComponent.width
                                height: resumePillComponent.height
                                radius: resumePillComponent.radius
                                color: resumeBtnMouse.containsMouse ? Qt.lighter(Theme.mhAccent, 1.15) : Theme.mhAccent
                            }
                        }

                        RowLayout {
                            id: pillInnerRow
                            anchors.centerIn: parent
                            spacing: 6
                            z: 10

                            Text {
                                text: "▶"
                                color: "#ffffff"
                                font.pixelSize: Math.round(11.5 * mhWindow.s)
                                font.bold: true
                            }

                            Text {
                                text: {
                                    var d = resumePillComponent.resData
                                    var isManga = Boolean(mhWindow.currentShowSummary && mhWindow.currentShowSummary.is_manga)
                                    if (resumePillComponent.hasResumeProgress) {
                                        return (isManga ? "Resume Ch " : "Resume EP ") + (d.ep_num || "1") + (d.time_str ? " (" + d.time_str + ")" : "")
                                    }
                                    return isManga ? "Start Reading" : "Play Show"
                                }
                                color: "#ffffff"
                                font.pixelSize: mhWindow.fontSmall
                                font.bold: true
                                elide: Text.ElideRight
                            }
                        }

                        MouseArea {
                            id: resumeBtnMouse
                            anchors.fill: parent
                            hoverEnabled: true
                            cursorShape: Qt.PointingHandCursor
                            onClicked: {
                                if (backend) backend.resumeMediaFolder(backend.currentPath)
                            }
                        }
                    }

                    component SyncplayPill: Rectangle {
                        visible: !(mhWindow.currentShowSummary && mhWindow.currentShowSummary.is_manga)
                        implicitHeight: Math.round(36 * mhWindow.s)
                        implicitWidth: syncShowInner.implicitWidth + Math.round(22 * mhWindow.s)
                        radius: Math.round(height / 2)
                        color: syncShowMouse.containsMouse ? Qt.rgba(Theme.mhAccent.r, Theme.mhAccent.g, Theme.mhAccent.b, 0.32) : "#221c1c28"
                        border.color: Theme.mhAccent
                        border.width: 1

                        RowLayout {
                            id: syncShowInner
                            anchors.centerIn: parent
                            spacing: 6
                            Text { text: "🔄"; font.pixelSize: mhWindow.fontSmall }
                            Text {
                                text: "Syncplay"
                                color: Theme.textPrimary
                                font.bold: true
                                font.pixelSize: mhWindow.fontSmall
                            }
                        }

                        MouseArea {
                            id: syncShowMouse
                            anchors.fill: parent
                            hoverEnabled: true
                            cursorShape: Qt.PointingHandCursor
                            onClicked: {
                                if (!backend) return
                                var t = (mhWindow.currentShowSummary && mhWindow.currentShowSummary.title) ? mhWindow.currentShowSummary.title : ""
                                mhSyncplayDialog.openForWork(backend.currentPath, t)
                            }
                        }
                    }

                    component OpenFindPill: Rectangle {
                        implicitHeight: Math.round(36 * mhWindow.s)
                        implicitWidth: openFindInner.implicitWidth + Math.round(22 * mhWindow.s)
                        radius: Math.round(height / 2)
                        color: openFindMouse.containsMouse ? Qt.rgba(Theme.mhAccent.r, Theme.mhAccent.g, Theme.mhAccent.b, 0.25) : "#221c1c28"
                        border.color: openFindMouse.containsMouse ? Theme.mhAccent : Theme.borderDim
                        border.width: 1

                        RowLayout {
                            id: openFindInner
                            anchors.centerIn: parent
                            spacing: 6
                            Text { text: "📂"; font.pixelSize: mhWindow.fontSmall }
                            Text {
                                text: "Open in Find"
                                color: Theme.textPrimary
                                font.bold: true
                                font.pixelSize: mhWindow.fontSmall
                            }
                        }

                        MouseArea {
                            id: openFindMouse
                            anchors.fill: parent
                            hoverEnabled: true
                            cursorShape: Qt.PointingHandCursor
                            onClicked: {
                                if (backend) backend.openInFindInstance(backend.currentPath)
                            }
                        }
                    }

                    RowLayout {
                        id: headerMainLayout
                        anchors.fill: parent
                        anchors.margins: Math.round(12 * mhWindow.s)
                        spacing: Math.round(14 * mhWindow.s)

                        Rectangle {
                            id: headerPosterBox
                            Layout.preferredWidth: Math.round((showHeaderBanner.layoutMode === 2 ? 64 : 86) * mhWindow.s)
                            Layout.preferredHeight: Math.round((showHeaderBanner.layoutMode === 2 ? 92 : 124) * mhWindow.s)
                            Layout.alignment: Qt.AlignTop
                            radius: Math.round(10 * mhWindow.s)
                            color: Theme.mhBgCard
                            border.color: Qt.rgba(Theme.mhAccent.r, Theme.mhAccent.g, Theme.mhAccent.b, 0.5)
                            border.width: 1
                            clip: true

                            readonly property bool hasPoster: mhWindow.currentShowSummary && mhWindow.currentShowSummary.poster !== undefined && mhWindow.currentShowSummary.poster !== ""

                            Image {
                                id: headerPosterImg
                                anchors.fill: parent
                                visible: headerPosterBox.hasPoster
                                source: visible ? ("file://" + mhWindow.currentShowSummary.poster) : ""
                                fillMode: Image.PreserveAspectCrop
                                asynchronous: true
                                cache: false
                                smooth: true
                                mipmap: true
                            }

                            Text {
                                anchors.centerIn: parent
                                visible: !headerPosterBox.hasPoster
                                text: (mhWindow.currentShowSummary && mhWindow.currentShowSummary.is_manga) ? "📖" : "📺"
                                font.pixelSize: Math.round((showHeaderBanner.layoutMode === 2 ? 24 : 32) * mhWindow.s)
                            }

                            MouseArea {
                                anchors.fill: parent
                                acceptedButtons: Qt.RightButton
                                onClicked: function(mouse) {
                                    if (!backend) return
                                    mhContext.targetPath = backend.currentPath
                                    mhContext.targetName = (mhWindow.currentShowSummary && mhWindow.currentShowSummary.title) ? mhWindow.currentShowSummary.title : "Show"
                                    mhContext.showPath = backend.currentPath
                                    mhContext.isDir = true
                                    mhContext.isAiringItem = false
                                    mhContext.popupSafe(headerPosterBox, mouse.x, mouse.y)
                                }
                            }
                        }

                        ColumnLayout {
                            Layout.fillWidth: true
                            Layout.fillHeight: true
                            spacing: Math.round(5 * mhWindow.s)

                            Text {
                                Layout.fillWidth: true
                                text: (mhWindow.currentShowSummary && mhWindow.currentShowSummary.title)
                                      ? mhWindow.currentShowSummary.title
                                      : ((backend && backend.breadcrumbs && backend.breadcrumbs.length > 0)
                                         ? backend.breadcrumbs[backend.breadcrumbs.length - 1].name
                                         : "Show")
                                color: Theme.textPrimary
                                font.pixelSize: Math.round((showHeaderBanner.layoutMode === 2 ? 16 : 20) * mhWindow.s)
                                font.bold: true
                                elide: Text.ElideRight
                            }

                            Flow {
                                Layout.fillWidth: true
                                spacing: 8

                                Text {
                                    text: ((mhWindow.currentShowSummary && mhWindow.currentShowSummary.is_manga) ? "Chapters: " : "Episodes: ") + ((mhWindow.currentShowSummary && mhWindow.currentShowSummary.episode_count !== undefined) ? mhWindow.currentShowSummary.episode_count : "0")
                                    color: Theme.mhAccent
                                    font.pixelSize: mhWindow.fontSmall
                                    font.bold: true
                                }
                                Text {
                                    visible: Boolean(mhWindow.currentShowSummary && mhWindow.currentShowSummary.is_airing)
                                    text: "•"
                                    color: Theme.textTertiary
                                    font.bold: true
                                }
                                Text {
                                    visible: Boolean(mhWindow.currentShowSummary && mhWindow.currentShowSummary.is_airing)
                                    text: "Total: " + ((mhWindow.currentShowSummary && mhWindow.currentShowSummary.total_airing_eps) ? mhWindow.currentShowSummary.total_airing_eps : "Unknown")
                                    color: "#fbbf24"
                                    font.pixelSize: mhWindow.fontSmall
                                    font.bold: true
                                }
                                Text { text: "•"; color: Theme.textTertiary; font.bold: true }
                                Text {
                                    text: (mhWindow.currentShowSummary && mhWindow.currentShowSummary.is_manga ? "Progress: " : "Time: ") + ((mhWindow.currentShowSummary && mhWindow.currentShowSummary.total_duration) ? mhWindow.currentShowSummary.total_duration : "-")
                                    color: Theme.textSecondary
                                    font.pixelSize: mhWindow.fontSmall
                                    font.bold: true
                                }
                                Text { text: "•"; color: Theme.textTertiary; font.bold: true }
                                Text {
                                    text: "Size: " + ((mhWindow.currentShowSummary && mhWindow.currentShowSummary.total_size) ? mhWindow.currentShowSummary.total_size : "0 B")
                                    color: Theme.textSecondary
                                    font.pixelSize: mhWindow.fontSmall
                                    font.bold: true
                                }
                                Text {
                                    visible: Boolean(mhWindow.currentShowSummary && mhWindow.currentShowSummary.rating)
                                    text: "•"
                                    color: Theme.textTertiary
                                    font.bold: true
                                }
                                Text {
                                    visible: Boolean(mhWindow.currentShowSummary && mhWindow.currentShowSummary.rating)
                                    text: "⭐ " + ((mhWindow.currentShowSummary && mhWindow.currentShowSummary.rating) ? mhWindow.currentShowSummary.rating : "")
                                    color: "#fbbf24"
                                    font.pixelSize: mhWindow.fontSmall
                                    font.bold: true
                                }
                            }

                            Text {
                                visible: showHeaderBanner.layoutMode !== 2
                                Layout.fillWidth: true
                                text: (mhWindow.currentShowSummary && mhWindow.currentShowSummary.overview)
                                      ? mhWindow.currentShowSummary.overview
                                      : "Local series folder with automatic episode tracking and audio/subtitle matching."
                                color: Theme.textSecondary
                                font.pixelSize: mhWindow.fontSmall
                                wrapMode: Text.WordWrap
                                elide: Text.ElideRight
                                maximumLineCount: 2
                            }

                            // Wrapping Flow for Half-Screen 16:9 Hyprland Tiling so Buttons NEVER Clip Off-Screen
                            Flow {
                                visible: showHeaderBanner.layoutMode !== 0
                                Layout.fillWidth: true
                                Layout.topMargin: 4
                                spacing: Math.round(8 * mhWindow.s)

                                ShowResumePill {}
                                SyncplayPill {}
                                OpenFindPill {}
                            }
                        }

                        ColumnLayout {
                            visible: showHeaderBanner.layoutMode === 0
                            Layout.alignment: Qt.AlignVCenter
                            spacing: 8

                            ShowResumePill {
                                Layout.alignment: Qt.AlignRight
                            }

                            SyncplayPill {
                                Layout.alignment: Qt.AlignRight
                            }

                            OpenFindPill {
                                Layout.alignment: Qt.AlignRight
                            }
                        }
                    }
                }

                // MOVIES FOLDER POSTER GRID
                GridView {
                    id: moviesCatalogGrid
                    visible: mhWindow.isMovieLibraryFolder
                    Layout.fillWidth: true
                    Layout.fillHeight: true
                    Layout.margins: Math.round(16 * mhWindow.s)
                    clip: true
                    cacheBuffer: Math.round(320 * mhWindow.s)
                    cellWidth: Math.round(176 * mhWindow.s)
                    cellHeight: Math.round(268 * mhWindow.s)
                    model: visible && backend ? backend.files : null

                    ScrollBar.vertical: ScrollBar { policy: ScrollBar.AsNeeded }
                    SmoothScroll {
                        target: moviesCatalogGrid
                        orientation: Qt.Vertical
                        baseStep: 280.0
                        useMediaHubScale: true
                        velocityBoostMax: 1.85
                        animDuration: 165
                    }

                    Text {
                        anchors.centerIn: parent
                        visible: moviesCatalogGrid.count === 0 && backend && backend.isLoadingDirectory
                        text: "⏳  Loading..."
                        color: Theme.textSecondary
                        font.pixelSize: mhWindow.fontLarge
                        font.bold: true
                    }

                    delegate: Item {
                        width: moviesCatalogGrid.cellWidth
                        height: moviesCatalogGrid.cellHeight

                        Rectangle {
                            id: movGridCard
                            anchors.fill: parent
                            anchors.margins: 6
                            radius: Math.round(12 * mhWindow.s)
                            color: movGridMouse.containsMouse ? Qt.rgba(Theme.mhAccent.r, Theme.mhAccent.g, Theme.mhAccent.b, 0.16) : Theme.mhBgCard
                            border.color: movGridMouse.containsMouse ? Theme.mhAccent : "#26ffffff"
                            border.width: movGridMouse.containsMouse ? 1.8 : 1

                            ColumnLayout {
                                anchors.fill: parent
                                anchors.margins: 6
                                spacing: 6

                                Rectangle {
                                    Layout.fillWidth: true
                                    Layout.fillHeight: true
                                    radius: Math.round(10 * mhWindow.s)
                                    color: "#10121a"
                                    clip: true

                                    readonly property string artUrl: (model.poster && model.poster !== "")
                                                                     ? ("file://" + model.poster)
                                                                     : ((model.thumb && model.thumb !== "") ? ("file://" + model.thumb) : "")

                                    Image {
                                        anchors.fill: parent
                                        visible: moviesCatalogGrid.visible && parent.artUrl !== ""
                                        source: visible ? parent.artUrl : ""
                                        fillMode: Image.PreserveAspectCrop
                                        sourceSize.width: Math.round(180 * mhWindow.s)
                                        sourceSize.height: Math.round(260 * mhWindow.s)
                                        asynchronous: true
                                        cache: false
                                        smooth: true
                                        mipmap: true
                                    }

                                    Text {
                                        anchors.centerIn: parent
                                        visible: parent.artUrl === ""
                                        text: model.is_dir ? "📁" : "🎬"
                                        font.pixelSize: Math.round(38 * mhWindow.s)
                                    }
                                }

                                Text {
                                    Layout.fillWidth: true
                                    text: (model.episode_title && model.episode_title !== "") ? model.episode_title : model.name
                                    color: Theme.textPrimary
                                    font.pixelSize: mhWindow.fontSmall
                                    font.bold: true
                                    horizontalAlignment: Text.AlignHCenter
                                    elide: Text.ElideRight
                                }
                            }

                            MouseArea {
                                id: movGridMouse
                                anchors.fill: parent
                                hoverEnabled: true
                                acceptedButtons: Qt.LeftButton | Qt.RightButton
                                cursorShape: Qt.PointingHandCursor
                                onClicked: function(mouse) {
                                    if (mouse.button === Qt.RightButton) {
                                        mhContext.targetPath = model.path || ""
                                        mhContext.targetName = model.name || ""
                                        mhContext.showPath = ""
                                        mhContext.isDir = Boolean(model.is_dir)
                                        mhContext.isAiringItem = false
                                        mhContext.popupSafe(movGridCard, mouse.x, mouse.y)
                                    } else {
                                        if (model.is_dir) {
                                            backend.navigateTo(model.path)
                                        } else {
                                            mhWindow.openMoviePage(model.path)
                                        }
                                    }
                                }
                            }
                        }
                    }
                }

                // SEASON SELECTOR BAR (Visible only when the show has > 1 non-empty season)
                Rectangle {
                    visible: !mhWindow.isMovieLibraryFolder && backend && backend.availableSeasons && backend.availableSeasons.length > 1
                    Layout.fillWidth: true
                    implicitHeight: Math.round(44 * mhWindow.s)
                    color: "transparent"

                    Flickable {
                        anchors.fill: parent
                        anchors.leftMargin: Math.round(14 * mhWindow.s)
                        anchors.rightMargin: Math.round(14 * mhWindow.s)
                        contentWidth: mhSeasonRow.implicitWidth
                        contentHeight: height
                        clip: true
                        boundsBehavior: Flickable.StopAtBounds

                        RowLayout {
                            id: mhSeasonRow
                            height: parent.height
                            spacing: Math.round(8 * mhWindow.s)

                            Repeater {
                                model: backend ? backend.availableSeasons : []
                                delegate: Rectangle {
                                    readonly property bool isCurrSeason: backend ? (backend.selectedSeason === modelData.season) : false
                                    implicitHeight: Math.round(30 * mhWindow.s)
                                    implicitWidth: mhSeasonLbl.implicitWidth + Math.round(24 * mhWindow.s)
                                    radius: height / 2
                                    color: isCurrSeason ? Theme.mhAccent : (mhSeasonMouse.containsMouse ? Qt.rgba(Theme.mhAccent.r, Theme.mhAccent.g, Theme.mhAccent.b, 0.24) : "#2a12141e")
                                    border.color: isCurrSeason ? "#ffffff" : Qt.rgba(Theme.mhAccent.r, Theme.mhAccent.g, Theme.mhAccent.b, 0.45)
                                    border.width: 1

                                    Text {
                                        id: mhSeasonLbl
                                        anchors.centerIn: parent
                                        text: modelData.label + " (" + modelData.count + ")"
                                        color: parent.isCurrSeason ? "#ffffff" : Theme.textSecondary
                                        font.pixelSize: mhWindow.fontSmall
                                        font.bold: true
                                    }

                                    MouseArea {
                                        id: mhSeasonMouse
                                        anchors.fill: parent
                                        hoverEnabled: true
                                        cursorShape: Qt.PointingHandCursor
                                        onClicked: if (backend) backend.setSelectedSeason(modelData.season)
                                    }
                                }
                            }
                        }
                    }
                }

                // EPISODES LIST (Theme-Aware Cards, Progress Bar & Badges)
                ListView {
                    id: episodesList
                    visible: !mhWindow.isMovieLibraryFolder
                    Layout.fillWidth: true
                    Layout.fillHeight: true
                    Layout.margins: Math.round(14 * mhWindow.s)
                    clip: true
                    cacheBuffer: Math.round(320 * mhWindow.s)
                    interactive: false
                    highlightFollowsCurrentItem: false
                    spacing: Math.round(8 * mhWindow.s)
                    model: visible && backend ? backend.files : null

                    ScrollBar.vertical: ScrollBar { policy: ScrollBar.AsNeeded }
                    SmoothScroll {
                        target: episodesList
                        orientation: Qt.Vertical
                        baseStep: 260.0
                        useMediaHubScale: true
                        velocityBoostMax: 1.85
                        animDuration: 165
                    }

                    Text {
                        anchors.centerIn: parent
                        visible: episodesList.count === 0 && backend && backend.isLoadingDirectory
                        text: "⏳  Loading..."
                        color: Theme.textSecondary
                        font.pixelSize: mhWindow.fontLarge
                        font.bold: true
                    }

                    delegate: Rectangle {
                        id: epRowBox
                        readonly property bool isMangaRow: Boolean(model.is_manga_item) || (backend ? backend.isMangaLibraryView : false)
                        width: episodesList.width - Math.round(10 * mhWindow.s)
                        height: Math.round((isMangaRow ? 88 : 78) * mhWindow.s)
                        radius: Math.round(12 * mhWindow.s)
                        color: epMouse.containsMouse
                               ? Qt.rgba(Theme.mhAccent.r, Theme.mhAccent.g, Theme.mhAccent.b, 0.16)
                               : Qt.rgba(Theme.mhBgCard.r, Theme.mhBgCard.g, Theme.mhBgCard.b, 0.78)
                        border.color: epMouse.containsMouse ? Theme.mhAccent : "#24ffffff"
                        border.width: epMouse.containsMouse ? 1.5 : 1

                        Component.onCompleted: {
                            if (!backend || !model.path) return
                            if (model.is_dir) {
                                if ((!model.poster || model.poster === "") && (!model.folder_previews || model.folder_previews.length === 0)) {
                                    backend.requestFolderPreview(model.path)
                                }
                            } else {
                                if (!model.thumb || model.thumb === "") {
                                    backend.requestItemThumbnail(model.path)
                                }
                                backend.requestEpisodeDetailedInfoAsync(model.path)
                            }
                        }

                        RowLayout {
                            anchors.fill: parent
                            anchors.leftMargin: Math.round(10 * mhWindow.s)
                            anchors.rightMargin: Math.round(12 * mhWindow.s)
                            spacing: Math.round(12 * mhWindow.s)

                            // Episode / Chapter Thumbnail with Lazy Rounded Mask
                            Rectangle {
                                id: epThumbContainer
                                Layout.preferredWidth: Math.round((epRowBox.isMangaRow ? 54 : 114) * mhWindow.s)
                                Layout.preferredHeight: Math.round((epRowBox.isMangaRow ? 74 : 64) * mhWindow.s)
                                radius: Math.round(10 * mhWindow.s)
                                color: "#14161f"

                                Rectangle {
                                    id: epThumbMask
                                    anchors.fill: parent
                                    radius: epThumbContainer.radius
                                    visible: false
                                    layer.enabled: episodesList.visible
                                    layer.smooth: true
                                }

                                Item {
                                    anchors.fill: parent
                                    layer.enabled: episodesList.visible
                                    layer.smooth: true
                                    layer.effect: MultiEffect {
                                        maskEnabled: true
                                        maskSource: epThumbMask
                                    }

                                    Image {
                                        id: epImg
                                        anchors.fill: parent
                                        visible: episodesList.visible && model.thumb !== undefined && model.thumb !== ""
                                        source: visible ? ("file://" + model.thumb) : ""
                                        fillMode: Image.PreserveAspectCrop
                                        sourceSize.width: Math.round(114 * mhWindow.s * 1.5)
                                        sourceSize.height: Math.round(64 * mhWindow.s * 1.5)
                                        asynchronous: true
                                        cache: false
                                        smooth: true
                                        mipmap: true
                                    }

                                    Rectangle {
                                        visible: model.is_watched === true || (model.progress !== undefined && model.progress >= 0.90)
                                        anchors.fill: parent
                                        color: "#9a07080d"

                                        Rectangle {
                                            anchors.centerIn: parent
                                            implicitWidth: epWatchedBadgeTxt.implicitWidth + Math.round(12 * mhWindow.s)
                                            implicitHeight: Math.round(20 * mhWindow.s)
                                            radius: Math.round(5 * mhWindow.s)
                                            color: Qt.rgba(Theme.mhAccent.r, Theme.mhAccent.g, Theme.mhAccent.b, 0.28)
                                            border.color: Theme.mhAccent
                                            border.width: 1

                                            Text {
                                                id: epWatchedBadgeTxt
                                                anchors.centerIn: parent
                                                text: epRowBox.isMangaRow ? "READ" : "WATCHED"
                                                color: "#ffffff"
                                                font.pixelSize: Math.round(8 * mhWindow.s)
                                                font.bold: true
                                                font.letterSpacing: 1.4
                                            }
                                        }
                                    }

                                    Rectangle {
                                        anchors.fill: parent
                                        visible: Boolean(model.is_missing_episode)
                                        color: "#1b1d28"

                                        Text {
                                            anchors.centerIn: parent
                                            text: "UNWATCHED"
                                            color: "#94a3b8"
                                            font.pixelSize: Math.round(8.5 * mhWindow.s)
                                            font.bold: true
                                            font.letterSpacing: 1.4
                                        }
                                    }

                                    Text {
                                        anchors.centerIn: parent
                                        visible: !epImg.visible && !Boolean(model.is_missing_episode)
                                        text: model.is_dir ? "📁" : "🎬"
                                        font.pixelSize: mhWindow.fontLarge
                                    }
                                }

                                Rectangle {
                                    anchors.fill: parent
                                    radius: epThumbContainer.radius
                                    color: "transparent"
                                    border.color: epMouse.containsMouse ? Theme.mhAccent : "#30ffffff"
                                    border.width: 1
                                }
                            }

                            // Episode Number Pill (Bound to Theme.mhAccent)
                            Rectangle {
                                visible: model.episode_num !== undefined && model.episode_num !== ""
                                Layout.preferredWidth: Math.max(Math.round(36 * mhWindow.s), epBadgeText.implicitWidth + 12)
                                Layout.preferredHeight: Math.round(24 * mhWindow.s)
                                radius: Math.round(6 * mhWindow.s)
                                color: Qt.rgba(Theme.mhAccent.r, Theme.mhAccent.g, Theme.mhAccent.b, model.is_watched ? 0.12 : 0.22)
                                border.color: Theme.mhAccent
                                border.width: 1

                                Text {
                                    id: epBadgeText
                                    anchors.centerIn: parent
                                    text: model.episode_num || ""
                                    color: model.is_watched ? Theme.textSecondary : Qt.lighter(Theme.mhAccent, 1.25)
                                    font.bold: true
                                    font.pixelSize: mhWindow.fontNormal
                                }
                            }

                            // Title & Metadata
                            ColumnLayout {
                                Layout.fillWidth: true
                                spacing: 4

                                RowLayout {
                                    Layout.fillWidth: true
                                    spacing: 8

                                    Text {
                                        Layout.fillWidth: true
                                        text: (model.episode_title && model.episode_title !== "") ? model.episode_title : (model.name || "")
                                        color: model.is_watched ? Theme.textSecondary : Theme.textPrimary
                                        font.bold: true
                                        font.pixelSize: mhWindow.fontNormal
                                        elide: Text.ElideRight
                                    }

                                    Rectangle {
                                        visible: model.is_new === true && !model.is_watched
                                        implicitWidth: epNewLbl.implicitWidth + 10
                                        implicitHeight: Math.round(17 * mhWindow.s)
                                        radius: Math.round(4 * mhWindow.s)
                                        color: "#22f59e0b"
                                        border.color: "#f59e0b"
                                        border.width: 1

                                        Text {
                                            id: epNewLbl
                                            anchors.centerIn: parent
                                            text: "NEW"
                                            color: "#fbbf24"
                                            font.pixelSize: Math.round(8.5 * mhWindow.s)
                                            font.bold: true
                                        }
                                    }

                                    Rectangle {
                                        visible: model.is_hdr === true
                                        implicitWidth: epHdrLbl.implicitWidth + Math.round(10 * mhWindow.s)
                                        implicitHeight: Math.round(16 * mhWindow.s)
                                        radius: Math.round(3 * mhWindow.s)
                                        color: "#28e2e8f0"
                                        border.color: "#e2e8f0"
                                        border.width: 1

                                        Text {
                                            id: epHdrLbl
                                            anchors.centerIn: parent
                                            text: "HDR"
                                            color: "#f1f5f9"
                                            font.pixelSize: Math.round(8 * mhWindow.s)
                                            font.bold: true
                                        }
                                    }
                                }

                                RowLayout {
                                    Layout.fillWidth: true
                                    spacing: 8

                                    Text {
                                        visible: model.duration_str !== undefined && model.duration_str !== ""
                                        text: "⏱ " + (model.duration_str || "")
                                        color: Theme.textSecondary
                                        font.pixelSize: Math.round(9.5 * mhWindow.s)
                                        font.bold: true
                                    }

                                    Text {
                                        visible: model.duration_str !== undefined && model.duration_str !== ""
                                        text: "•"
                                        color: Theme.textTertiary
                                    }

                                    Text {
                                        text: "💾 " + (model.size || "")
                                        color: Theme.textSecondary
                                        font.pixelSize: Math.round(9.5 * mhWindow.s)
                                        font.bold: true
                                    }

                                    Rectangle {
                                        visible: model.has_arabic_sub === true
                                        implicitWidth: arBadgeTxt.implicitWidth + 8
                                        implicitHeight: Math.round(17 * mhWindow.s)
                                        radius: Math.round(4 * mhWindow.s)
                                        color: Qt.rgba(Theme.mhAccent.r, Theme.mhAccent.g, Theme.mhAccent.b, 0.22)
                                        border.color: Theme.mhAccent
                                        border.width: 1

                                        Text {
                                            id: arBadgeTxt
                                            anchors.centerIn: parent
                                            text: "ar"
                                            color: Qt.lighter(Theme.mhAccent, 1.3)
                                            font.pixelSize: Math.round(9 * mhWindow.s)
                                            font.bold: true
                                        }
                                    }
                                }

                                // Theme-Colored Episode Progress Bar
                                Rectangle {
                                    Layout.fillWidth: true
                                    height: Math.round(4 * mhWindow.s)
                                    radius: height / 2
                                    color: "#22ffffff"
                                    clip: true
                                    visible: (model.progress !== undefined && model.progress > 0.005) || model.is_watched === true

                                    Rectangle {
                                        width: parent.width * Math.min(1.0, Math.max(0.0, model.progress || 0.0))
                                        height: parent.height
                                        radius: parent.radius
                                        color: Theme.mhAccent
                                    }
                                }
                            }

                            // Theme-Colored Watched Checkmark Badge
                            Rectangle {
                                visible: model.is_watched === true
                                Layout.preferredWidth: Math.round(22 * mhWindow.s)
                                Layout.preferredHeight: Math.round(22 * mhWindow.s)
                                radius: Layout.preferredWidth / 2
                                color: Theme.mhAccent

                                Text {
                                    anchors.centerIn: parent
                                    text: "✓"
                                    color: "#ffffff"
                                    font.bold: true
                                    font.pixelSize: Math.round(11 * mhWindow.s)
                                }
                            }
                        }

                        MouseArea {
                            id: epMouse
                            anchors.fill: parent
                            hoverEnabled: true
                            acceptedButtons: Qt.LeftButton | Qt.RightButton
                            cursorShape: Qt.PointingHandCursor
                            onClicked: function(mouse) {
                                if (mouse.button === Qt.RightButton) {
                                    mhContext.targetPath = model.path || ""
                                    mhContext.targetName = model.name || ""
                                    mhContext.showPath = ""
                                    mhContext.isDir = Boolean(model.is_dir)
                                    mhContext.isAiringItem = false
                                    mhContext.popupSafe(epRowBox, mouse.x, mouse.y)
                                } else {
                                    backend.openEntry(model.path)
                                }
                            }
                        }
                    }
                }
            }
        }

        // Floating Toast Banner
        Rectangle {
            visible: mhWindow.activeToastText !== ""
            anchors.bottom: parent.bottom
            anchors.bottomMargin: Math.round(24 * mhWindow.s)
            anchors.horizontalCenter: parent.horizontalCenter
            z: 999
            implicitWidth: toastMsg.implicitWidth + 26
            implicitHeight: Math.round(36 * mhWindow.s)
            radius: height / 2
            color: "#f0141620"
            border.color: Theme.mhAccent
            border.width: 1

            Text {
                id: toastMsg
                anchors.centerIn: parent
                text: mhWindow.activeToastText
                color: Theme.textPrimary
                font.bold: true
                font.pixelSize: mhWindow.fontNormal
            }
        }
    }

    MediaHubContextMenu {
        id: mhContext
        onRequestAiringLinkModal: function(aid, aTitle) {
            mhAiringLinkDialog.openForAiring(aid, aTitle)
        }
        onRequestSyncplayPicker: function(workPath, workTitle) {
            mhSyncplayDialog.openForWork(workPath, workTitle)
        }
        onRequestChangeMangaPoster: function(workPath) {
            if (!backend || !workPath) return
            mhWindow.activeMangaPosterDir = workPath
            backend.openInternalPicker("file", "*.png;*.jpg;*.jpeg;*.webp;*.bmp", "Select Manga Poster Image")
        }
    }

    SyncplayPickerDialog {
        id: mhSyncplayDialog
        useMediaHubTheme: true
    }

    Dialog {
        id: mhAiringLinkDialog
        title: "Link Airing Anime with Media Hub Work"
        modal: true
        anchors.centerIn: Overlay.overlay
        width: Math.min(Math.round(520 * mhWindow.s), mhWindow.width - 24)
        height: Math.min(Math.round(440 * mhWindow.s), mhWindow.height - 24)

        property string targetAiringId: ""
        property string targetAiringTitle: ""
        property var candidatesList: []
        property bool browsingCustomLink: false

        function openForAiring(aid, title) {
            targetAiringId = aid
            targetAiringTitle = title
            mhLinkFilterField.text = ""
            candidatesList = backend ? backend.getMediaHubLinkCandidates() : []
            mhAiringLinkDialog.open()
            mhLinkFilterField.forceActiveFocus()
        }

        Connections {
            target: backend
            function onPickerCompleted(paths) {
                if (paths.length > 0 && mhAiringLinkDialog.browsingCustomLink) {
                    mhAiringLinkDialog.browsingCustomLink = false
                    backend.linkAiringToMediaFolder(mhAiringLinkDialog.targetAiringId, paths[0])
                    mhAiringLinkDialog.close()
                }
            }
        }

        background: Rectangle {
            color: Theme.bgSurface
            border.color: Theme.mhAccent
            border.width: 1
            radius: Theme.radiusLarge
        }

        header: Rectangle {
            implicitHeight: Math.round(44 * mhWindow.s)
            height: implicitHeight
            color: Theme.bgCard
            radius: Theme.radiusLarge
            RowLayout {
                anchors.fill: parent
                anchors.leftMargin: 16
                anchors.rightMargin: 16
                Text {
                    Layout.fillWidth: true
                    text: "🔗 Link '" + mhAiringLinkDialog.targetAiringTitle + "' with Local Work"
                    color: Theme.textPrimary
                    font.pixelSize: mhWindow.fontMedium
                    font.bold: true
                    elide: Text.ElideRight
                }
            }
        }

        ColumnLayout {
            anchors.fill: parent
            spacing: 10

            RowLayout {
                Layout.fillWidth: true
                spacing: 8
                TextField {
                    id: mhLinkFilterField
                    Layout.fillWidth: true
                    placeholderText: "🔍 Search your Media Hub works..."
                    color: Theme.textPrimary
                    font.pixelSize: mhWindow.fontNormal
                    selectByMouse: true
                    background: Rectangle {
                        implicitHeight: Math.round(32 * mhWindow.s)
                        color: Theme.bgCard
                        radius: Theme.radiusSmall
                        border.color: mhLinkFilterField.activeFocus ? Theme.mhAccent : Theme.borderDim
                    }
                }
                Button {
                    text: "📂 Browse Folder..."
                    onClicked: {
                        mhAiringLinkDialog.browsingCustomLink = true
                        if (backend) backend.openInternalPicker("folder", "", "Select Local Anime Folder to Link")
                    }
                    contentItem: Text {
                        text: parent.text
                        color: Theme.textPrimary
                        font.bold: true
                        font.pixelSize: mhWindow.fontSmall
                        horizontalAlignment: Text.AlignHCenter
                    }
                    background: Rectangle {
                        implicitWidth: Math.round(130 * mhWindow.s)
                        implicitHeight: Math.round(32 * mhWindow.s)
                        color: parent.hovered ? Theme.bgHover : Theme.bgCard
                        border.color: Theme.borderDim
                        radius: Theme.radiusSmall
                    }
                }
            }

            Rectangle {
                Layout.fillWidth: true
                Layout.fillHeight: true
                color: Theme.bgBase
                radius: Theme.radiusMedium
                border.color: Theme.borderDim
                clip: true

                ListView {
                    anchors.fill: parent
                    anchors.margins: 6
                    spacing: 4
                    clip: true
                    model: {
                        var q = mhLinkFilterField.text.trim().toLowerCase()
                        var all = mhAiringLinkDialog.candidatesList || []
                        if (q === "") return all
                        var filtered = []
                        for (var i = 0; i < all.length; i++) {
                            if (all[i].name.toLowerCase().indexOf(q) !== -1 || all[i].path.toLowerCase().indexOf(q) !== -1) {
                                filtered.push(all[i])
                            }
                        }
                        return filtered
                    }

                    delegate: Rectangle {
                        width: ListView.view.width
                        height: Math.round(40 * mhWindow.s)
                        radius: Theme.radiusSmall
                        color: mhCandMouse.containsMouse ? Theme.bgHover : Theme.bgCard
                        border.color: mhCandMouse.containsMouse ? Theme.mhAccent : Theme.borderDim

                        RowLayout {
                            anchors.fill: parent
                            anchors.leftMargin: 12
                            anchors.rightMargin: 12
                            spacing: 10
                            Text { text: "📺"; font.pixelSize: mhWindow.fontMedium }
                            ColumnLayout {
                                Layout.fillWidth: true
                                spacing: 1
                                Text {
                                    Layout.fillWidth: true
                                    text: modelData.name
                                    color: Theme.textPrimary
                                    font.bold: true
                                    font.pixelSize: mhWindow.fontNormal
                                    elide: Text.ElideRight
                                }
                                Text {
                                    Layout.fillWidth: true
                                    text: modelData.path
                                    color: Theme.textTertiary
                                    font.family: "monospace"
                                    font.pixelSize: Math.round(8.5 * mhWindow.s)
                                    elide: Text.ElideMiddle
                                }
                            }
                        }

                        MouseArea {
                            id: mhCandMouse
                            anchors.fill: parent
                            hoverEnabled: true
                            cursorShape: Qt.PointingHandCursor
                            onClicked: {
                                if (backend) {
                                    backend.linkAiringToMediaFolder(mhAiringLinkDialog.targetAiringId, modelData.path)
                                }
                                mhAiringLinkDialog.close()
                            }
                        }
                    }
                }
            }

            RowLayout {
                Layout.fillWidth: true
                Item { Layout.fillWidth: true }
                Button {
                    text: "Cancel"
                    onClicked: mhAiringLinkDialog.close()
                    contentItem: Text {
                        text: parent.text
                        color: Theme.textSecondary
                        font.pixelSize: mhWindow.fontNormal
                        horizontalAlignment: Text.AlignHCenter
                    }
                    background: Rectangle {
                        implicitWidth: Math.round(85 * mhWindow.s)
                        implicitHeight: Math.round(32 * mhWindow.s)
                        color: parent.hovered ? Theme.bgHover : "transparent"
                        border.color: Theme.borderDim
                        radius: Theme.radiusSmall
                    }
                }
            }
        }
    }
}

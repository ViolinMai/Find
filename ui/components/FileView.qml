import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import ".."

Rectangle {
    id: root
    color: "transparent"

    property var appWindow: null

    readonly property bool showModifiedCol: width >= Math.round(420 * Theme.scaleFactor)
    readonly property bool showSizeCol: width >= Math.round(290 * Theme.scaleFactor)
    property string hoveredSubfolderPath: ""
    property var scrollMemoryMap: ({})
    property string activeTrackedDir: ""
    property bool isRestoringScroll: false
    readonly property bool hasOpenModal: permDeleteDialog.visible || airingLinkDialog.visible || desktopMakerModal.visible || propertiesModal.visible || batchRenameModal.visible || syncplayPickerModal.visible || dolphinMenu.visible || dolphinMenu.hasDialogOpen || backgroundMenu.visible
    property int pendingScrollRow: -1
    property int pendingScrollRetries: 0
    property string activeMangaPosterDir: ""

    Connections {
        target: backend
        function onPickerCompleted(paths) {
            if (paths && paths.length > 0 && root.activeMangaPosterDir !== "") {
                var targetDir = root.activeMangaPosterDir
                root.activeMangaPosterDir = ""
                backend.setMangaCustomPoster(targetDir, paths[0])
            }
        }
    }

    function openSyncplayForFolder(dirPath) {
        if (!dirPath) return
        var parts = String(dirPath).replace(/\/+$/, "").split("/")
        var title = parts.length > 0 ? parts[parts.length - 1] : "Work"
        syncplayPickerModal.openForWork(dirPath, title)
    }

    function saveScrollForCurrentDir() {
        if (!backend || isRestoringScroll || !activeTrackedDir || activeTrackedDir === "mediahub://") return
        var isGrid = backend.viewMode === "grid"
        var av = isGrid ? fileGridView : fileListView
        if (!av || av.count <= 0) return
        var curY = Math.max(0, av.contentY)
        var topIdx = isGrid
                     ? Math.max(0, Math.floor(curY / Math.max(1, fileGridView.cellHeight)) * Math.max(1, fileGridView.actualCols))
                     : Math.max(0, Math.floor(curY / Math.max(1, fileListView.uniformRowHeight)))
        var topEnt = backend.files ? backend.files.get_entry_at(Math.min(av.count - 1, topIdx)) : null
        scrollMemoryMap[activeTrackedDir] = {
            y: curY,
            topPath: topEnt ? String(topEnt.path || "") : "",
            viewMode: backend.viewMode
        }
    }

    function restoreScrollForDir(dirPath) {
        if (!backend || !dirPath || dirPath === "mediahub://") return
        if (backend.hasPendingScrollTarget || root.pendingScrollRow >= 0) {
            var pRow = backend.consumePendingScrollRow()
            if (pRow >= 0) {
                root.smartScrollToRow(pRow, true)
            } else if (root.pendingScrollRow >= 0) {
                root.smartScrollToRow(root.pendingScrollRow, true)
            }
            return
        }
        var mem = scrollMemoryMap[dirPath]
        var isGrid = backend.viewMode === "grid"
        var av = isGrid ? fileGridView : fileListView
        var scroller = isGrid ? gridSmoothScroller : listSmoothScroller
        if (!av) return

        isRestoringScroll = true
        if (scroller) scroller.stopScroll()

        var targetY = 0
        if (mem) {
            if (mem.topPath && backend.files) {
                var idx = backend.files.get_row_for_path(mem.topPath)
                if (idx >= 0) {
                    if (isGrid) {
                        var cols = Math.max(1, fileGridView.actualCols)
                        targetY = Math.floor(idx / cols) * Math.max(1, fileGridView.cellHeight)
                    } else {
                        targetY = idx * Math.max(1, fileListView.uniformRowHeight)
                    }
                } else {
                    targetY = mem.y || 0
                }
            } else {
                targetY = mem.y || 0
            }
        }
        var maxY = Math.max(0, av.contentHeight - av.height)
        av.contentY = Math.max(0, Math.min(maxY, targetY))
        if (scroller) scroller.stopScroll()
        restoreScrollResetTimer.restart()
    }

    Timer {
        id: restoreScrollResetTimer
        interval: 60
        repeat: false
        onTriggered: root.isRestoringScroll = false
    }

    function extractDropUrls(drop) {
        var urls = []
        if (drop.hasUrls) {
            for (var i = 0; i < drop.urls.length; i++) {
                urls.push(drop.urls[i].toString())
            }
        } else if (drop.text && drop.text.trim() !== "") {
            urls = drop.text.trim().split(/\r?\n/)
        }
        return urls
    }

    function currentGridColumns() {
        return fileGridView.actualCols > 0 ? fileGridView.actualCols : 1
    }

    Timer {
        id: pendingScrollRetryTimer
        interval: 45
        repeat: false
        onTriggered: {
            if (root.pendingScrollRow >= 0 && root.pendingScrollRetries < 8) {
                root.pendingScrollRetries += 1
                root.smartScrollToRow(root.pendingScrollRow, true)
            } else {
                root.pendingScrollRow = -1
                root.pendingScrollRetries = 0
            }
        }
    }

    function smartScrollToRow(rowIdx, centerInView) {
        if (!backend || rowIdx < 0) return
        var isGrid = backend.viewMode === "grid"
        var av = isGrid ? fileGridView : fileListView
        var scroller = isGrid ? gridSmoothScroller : listSmoothScroller
        if (!av || av.count <= rowIdx || av.height <= 10) {
            root.pendingScrollRow = rowIdx
            pendingScrollRetryTimer.restart()
            return
        }
        root.pendingScrollRow = -1
        root.pendingScrollRetries = 0
        if (scroller) scroller.stopScroll()

        av.currentIndex = rowIdx
        var itemH = isGrid ? Math.max(1, fileGridView.cellHeight) : Math.max(1, fileListView.uniformRowHeight)
        var itemY = isGrid
                    ? Math.floor(rowIdx / Math.max(1, fileGridView.actualCols)) * itemH
                    : rowIdx * itemH
        var curY = Math.max(0, av.contentY)
        var viewH = av.height

        var comfortablyVisible = (itemY >= curY + 12) && ((itemY + itemH) <= (curY + viewH - 12))
        if (!comfortablyVisible) {
            var mode = centerInView ? ListView.Center : ListView.Contain
            var gMode = centerInView ? GridView.Center : GridView.Contain
            if (isGrid) {
                fileGridView.positionViewAtIndex(rowIdx, gMode)
            } else {
                fileListView.positionViewAtIndex(rowIdx, mode)
            }
            var maxY = Math.max(0, av.contentHeight - viewH)
            if (av.contentY > maxY) av.contentY = maxY
            if (av.contentY < 0) av.contentY = 0
        }
    }

    function syncViewScrollToSelection(centerInView) {
        if (!backend) return
        var rowIdx = backend.getSelectedRowIndex()
        if (rowIdx < 0) {
            rowIdx = backend.consumePendingScrollRow()
        }
        if (rowIdx < 0) return
        root.smartScrollToRow(rowIdx, centerInView)
    }

    Connections {
        target: backend
        function onCurrentPathChanged() {
            root.saveScrollForCurrentDir()
            root.activeTrackedDir = backend ? backend.currentPath : ""
        }
        function onDirectoryModelLoaded(loadedPath) {
            root.activeTrackedDir = loadedPath
            Qt.callLater(function() { root.restoreScrollForDir(loadedPath) })
        }
        function onScrollToSelectionRequested() {
            root.syncViewScrollToSelection(true)
        }
        function onScrollToRowRequested(rowIdx, isPulse) {
            root.pendingScrollRetries = 0
            Qt.callLater(function() { root.smartScrollToRow(rowIdx, true) })
        }
    }

    Component.onCompleted: {
        if (backend && backend.hasPendingScrollTarget) {
            var r = backend.consumePendingScrollRow()
            if (r >= 0) {
                root.smartScrollToRow(r, true)
            }
        }
    }

    function openRenameForSelected() {
        if (!backend) return
        if (backend.selectedPaths && backend.selectedPaths.length > 1) {
            batchRenameModal.openForPaths(backend.selectedPaths)
            return
        }
        if (backend.selectedItem && backend.selectedItem.path) {
            dolphinMenu.targetPath = backend.selectedItem.path
            dolphinMenu.targetName = backend.selectedItem.name
            dolphinMenu.isDir = backend.selectedItem.is_dir
            dolphinMenu.openRenameModal()
        }
    }

    BatchRenameDialog {
        id: batchRenameModal
    }

    DesktopMakerDialog {
        id: desktopMakerModal
    }

    PropertiesDialog {
        id: propertiesModal
    }

    SyncplayPickerDialog {
        id: syncplayPickerModal
        useMediaHubTheme: false
    }

    function openPropertiesForSelected() {
        if (!backend) return
        var p = (backend.selectedItem && backend.selectedItem.path) ? backend.selectedItem.path : backend.currentPath
        propertiesModal.openForPath(p)
    }

    function promptPermanentDelete(targetPath, isEmptyAll) {
        permDeleteDialog.targetPath = targetPath || ""
        permDeleteDialog.emptyAllMode = Boolean(isEmptyAll)
        permDeleteDialog.open()
    }

    Dialog {
        id: permDeleteDialog
        title: "Confirm Permanent Deletion"
        modal: true
        anchors.centerIn: Overlay.overlay
        width: Math.min(Math.round(420 * Theme.scaleFactor), root.width - 24)
        padding: 16

        property string targetPath: ""
        property bool emptyAllMode: false

        background: Rectangle {
            color: Theme.bgSurface
            border.color: Theme.textDanger
            border.width: 1
            radius: Theme.radiusLarge
        }

        header: Rectangle {
            implicitHeight: Math.round(42 * Theme.scaleFactor)
            height: implicitHeight
            color: Theme.bgCard
            radius: Theme.radiusLarge
            Text {
                anchors.left: parent.left
                anchors.leftMargin: 16
                anchors.verticalCenter: parent.verticalCenter
                text: permDeleteDialog.emptyAllMode ? "🔥 Empty Entire Trash?" : "🔥 Permanently Delete Item(s)?"
                color: Theme.textDanger
                font.pixelSize: Theme.fontSizeMedium
                font.bold: true
            }
        }

        contentItem: ColumnLayout {
            spacing: 12

            Text {
                Layout.fillWidth: true
                text: permDeleteDialog.emptyAllMode
                      ? ("Are you sure you want to permanently erase all " + (backend ? backend.trashItemCount : 0) + " item(s) (" + (backend ? backend.trashTotalSize : "0 B") + ") in the Trash?\n\nThis action cannot be undone!")
                      : "Are you sure you want to permanently delete the selected item(s)?\n\nThis action cannot be undone!"
                color: Theme.textSecondary
                font.pixelSize: Theme.fontSizeNormal
                wrapMode: Text.WordWrap
            }

            RowLayout {
                Layout.fillWidth: true
                spacing: 8
                Item { Layout.fillWidth: true }

                Button {
                    text: "Cancel"
                    onClicked: permDeleteDialog.close()
                    contentItem: Text {
                        text: parent.text
                        color: Theme.textSecondary
                        font.pixelSize: Theme.fontSizeNormal
                        horizontalAlignment: Text.AlignHCenter
                    }
                    background: Rectangle {
                        implicitWidth: Math.round(80 * Theme.scaleFactor)
                        implicitHeight: Math.round(32 * Theme.scaleFactor)
                        color: parent.hovered ? Theme.bgHover : "transparent"
                        border.color: Theme.borderDim
                        radius: Theme.radiusSmall
                    }
                }

                Button {
                    text: "🔥 Delete Forever"
                    onClicked: {
                        if (backend) {
                            if (permDeleteDialog.emptyAllMode) {
                                backend.emptyTrash()
                            } else {
                                backend.deletePermanently(permDeleteDialog.targetPath)
                            }
                        }
                        permDeleteDialog.close()
                    }
                    contentItem: Text {
                        text: parent.text
                        color: "#ffffff"
                        font.bold: true
                        font.pixelSize: Theme.fontSizeNormal
                        horizontalAlignment: Text.AlignHCenter
                    }
                    background: Rectangle {
                        implicitWidth: Math.round(145 * Theme.scaleFactor)
                        implicitHeight: Math.round(32 * Theme.scaleFactor)
                        color: parent.hovered ? "#dc2626" : "#b91c1c"
                        radius: Theme.radiusSmall
                    }
                }
            }
        }
    }

    Dialog {
        id: airingLinkDialog
        title: "Link Airing Anime with Media Hub Work"
        modal: true
        anchors.centerIn: Overlay.overlay
        width: Math.min(Math.round(520 * Theme.scaleFactor), root.width - 24)
        height: Math.min(Math.round(440 * Theme.scaleFactor), root.height - 24)

        property string targetAiringId: ""
        property string targetAiringTitle: ""
        property var candidatesList: []

        function openForAiring(aid, title) {
            targetAiringId = aid
            targetAiringTitle = title
            linkFilterField.text = ""
            candidatesList = backend ? backend.getMediaHubLinkCandidates() : []
            airingLinkDialog.open()
            linkFilterField.forceActiveFocus()
        }

        Connections {
            target: backend
            function onPickerCompleted(paths) {
                if (paths.length > 0 && airingLinkDialog.browsingCustomLink) {
                    airingLinkDialog.browsingCustomLink = false
                    backend.linkAiringToMediaFolder(airingLinkDialog.targetAiringId, paths[0])
                    airingLinkDialog.close()
                }
            }
        }

        property bool browsingCustomLink: false

        background: Rectangle {
            color: Theme.bgSurface
            border.color: Theme.accent
            border.width: 1
            radius: Theme.radiusLarge
        }

        header: Rectangle {
            implicitHeight: Math.round(44 * Theme.scaleFactor)
            height: implicitHeight
            color: Theme.bgCard
            radius: Theme.radiusLarge
            RowLayout {
                anchors.fill: parent
                anchors.leftMargin: 16
                anchors.rightMargin: 16
                Text {
                    Layout.fillWidth: true
                    text: "🔗 Link '" + airingLinkDialog.targetAiringTitle + "' with Local Work"
                    color: Theme.textPrimary
                    font.pixelSize: Theme.fontSizeMedium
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
                    id: linkFilterField
                    Layout.fillWidth: true
                    placeholderText: "🔍 Search your Media Hub works..."
                    color: Theme.textPrimary
                    font.pixelSize: Theme.fontSizeNormal
                    selectByMouse: true
                    background: Rectangle {
                        implicitHeight: Math.round(32 * Theme.scaleFactor)
                        color: Theme.bgCard
                        radius: Theme.radiusSmall
                        border.color: linkFilterField.activeFocus ? Theme.accent : Theme.borderDim
                    }
                }
                Button {
                    text: "📂 Browse Folder..."
                    onClicked: {
                        airingLinkDialog.browsingCustomLink = true
                        if (backend) backend.openInternalPicker("folder", "", "Select Local Anime Folder to Link")
                    }
                    contentItem: Text {
                        text: parent.text
                        color: Theme.textPrimary
                        font.bold: true
                        font.pixelSize: Theme.fontSizeSmall
                        horizontalAlignment: Text.AlignHCenter
                    }
                    background: Rectangle {
                        implicitWidth: Math.round(130 * Theme.scaleFactor)
                        implicitHeight: Math.round(32 * Theme.scaleFactor)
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
                        var q = linkFilterField.text.trim().toLowerCase()
                        var all = airingLinkDialog.candidatesList || []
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
                        height: Math.round(40 * Theme.scaleFactor)
                        radius: Theme.radiusSmall
                        color: candMouse.containsMouse ? Theme.bgHover : Theme.bgCard
                        border.color: candMouse.containsMouse ? Theme.accent : Theme.borderDim

                        RowLayout {
                            anchors.fill: parent
                            anchors.leftMargin: 12
                            anchors.rightMargin: 12
                            spacing: 10
                            Text { text: "📺"; font.pixelSize: Theme.fontSizeMedium }
                            ColumnLayout {
                                Layout.fillWidth: true
                                spacing: 1
                                Text {
                                    Layout.fillWidth: true
                                    text: modelData.name
                                    color: Theme.textPrimary
                                    font.bold: true
                                    font.pixelSize: Theme.fontSizeNormal
                                    elide: Text.ElideRight
                                }
                                Text {
                                    Layout.fillWidth: true
                                    text: modelData.path
                                    color: Theme.textTertiary
                                    font.family: "monospace"
                                    font.pixelSize: Math.round(8.5 * Theme.scaleFactor)
                                    elide: Text.ElideMiddle
                                }
                            }
                        }

                        MouseArea {
                            id: candMouse
                            anchors.fill: parent
                            hoverEnabled: true
                            cursorShape: Qt.PointingHandCursor
                            onClicked: {
                                if (backend) {
                                    backend.linkAiringToMediaFolder(airingLinkDialog.targetAiringId, modelData.path)
                                }
                                airingLinkDialog.close()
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
                    onClicked: airingLinkDialog.close()
                    contentItem: Text {
                        text: parent.text
                        color: Theme.textSecondary
                        font.pixelSize: Theme.fontSizeNormal
                        horizontalAlignment: Text.AlignHCenter
                    }
                    background: Rectangle {
                        implicitWidth: Math.round(85 * Theme.scaleFactor)
                        implicitHeight: Math.round(32 * Theme.scaleFactor)
                        color: parent.hovered ? Theme.bgHover : "transparent"
                        border.color: Theme.borderDim
                        radius: Theme.radiusSmall
                    }
                }
            }
        }
    }

    DolphinContextMenu {
        id: dolphinMenu
        onRequestDesktopMaker: function(execPath) {
            desktopMakerModal.openForExecutable(execPath)
        }
        onRequestPermanentDelete: function(tPath) {
            root.promptPermanentDelete(tPath, false)
        }
        onRequestProperties: function(tPath) {
            propertiesModal.openForPath(tPath)
        }
        onRequestAiringLinkModal: function(aid, aTitle) {
            airingLinkDialog.openForAiring(aid, aTitle)
        }
        onRequestBatchRename: function() {
            if (backend && backend.selectedPaths && backend.selectedPaths.length > 1) {
                batchRenameModal.openForPaths(backend.selectedPaths)
            }
        }
        onRequestSyncplayPicker: function(workPath, workTitle) {
            syncplayPickerModal.openForWork(workPath, workTitle)
        }
        onRequestChangeMangaPoster: function(workPath) {
            if (!backend || !workPath) return
            root.activeMangaPosterDir = workPath
            backend.openInternalPicker("file", "*.png;*.jpg;*.jpeg;*.webp;*.bmp", "Select Manga Poster Image")
        }
    }

    StyledMenu {
        id: backgroundMenu

        StyledMenuItem {
            iconGlyph: "📁"
            text: "New Folder"
            font.bold: true
            onTriggered: if (root.appWindow) root.appWindow.openNewItemDialog("folder")
        }
        StyledMenuItem {
            iconGlyph: "📄"
            text: "New Text File"
            onTriggered: if (root.appWindow) root.appWindow.openNewItemDialog("txt")
        }
        MenuSeparator {
            contentItem: Rectangle { implicitHeight: 1; color: Theme.borderDim }
        }
        StyledMenuItem {
            iconGlyph: "📋"
            text: "Paste Here"
            shortcutText: "Ctrl+V"
            enabled: backend ? ((backend.hasClipboardItems || backend.getClipboardPath() !== "") && backend.currentPath !== "recent://" && backend.currentPath !== "trash://" && backend.currentPath !== "mediahub://" && backend.currentPath !== "favorites://") : false
            onTriggered: {
                if (root.appWindow) {
                    root.appWindow.triggerPasteInCurrentFolder()
                } else if (backend) {
                    backend.pasteToFolder(backend.currentPath)
                }
            }
        }
        StyledMenuItem {
            visible: backend ? backend.canResumeFolder(backend.currentPath) : false
            iconGlyph: "▶"
            text: "Resume Last Episode Here"
            font.bold: true
            onTriggered: if (backend) backend.resumeMediaFolder(backend.currentPath)
        }
        StyledMenuItem {
            visible: backend ? backend.canInstallFontsFrom(backend.currentPath) : false
            iconGlyph: "🔤"
            text: "Install All Fonts in Folder"
            font.bold: true
            onTriggered: if (backend) backend.prepareFontInstall(backend.currentPath, "")
        }
        StyledMenuItem {
            iconGlyph: "⭐"
            text: "Pin Current Folder to Favorites"
            onTriggered: if (backend) backend.addToFavorites(backend.currentPath)
        }
        StyledMenuItem {
            iconGlyph: "💻"
            text: "Open in Terminal"
            onTriggered: backend.openInTerminal(backend.currentPath)
        }
        MenuSeparator {
            contentItem: Rectangle { implicitHeight: 1; color: Theme.borderDim }
        }
        StyledMenuItem {
            text: "Show Hidden Files"
            shortcutText: "Ctrl+H"
            checkable: true
            checked: backend ? backend.showHidden : false
            onTriggered: if (backend) backend.toggleShowHidden()
        }
        StyledMenuItem {
            visible: backend ? backend.isMediaLibraryView : false
            text: "Show Subtitle Files in Media Library"
            shortcutText: "C"
            checkable: true
            checked: backend ? backend.showSubtitlesInMedia : false
            onTriggered: if (backend) backend.toggleSubtitlesInMedia()
        }
        StyledMenuItem {
            iconGlyph: "⟳"
            text: "Sync Jellyfin & Refresh"
            shortcutText: "Ctrl+R"
            onTriggered: if (backend) backend.syncJellyfinAndRefresh()
        }
        MenuSeparator {
            contentItem: Rectangle { implicitHeight: 1; color: Theme.borderDim }
        }
        StyledMenuItem {
            iconGlyph: "ℹ️"
            text: "Folder Properties & Permissions"
            shortcutText: "Alt+Enter"
            onTriggered: propertiesModal.openForPath(backend ? backend.currentPath : "")
        }
    }

    DropArea {
        id: viewDropArea
        anchors.fill: parent
        z: 5
        property bool canAcceptCurrentDrag: false

        Rectangle {
            anchors.fill: parent
            anchors.margins: 4
            radius: Theme.radiusLarge
            color: "#180078d4"
            border.color: Theme.accent
            border.width: 2
            visible: viewDropArea.containsDrag && viewDropArea.canAcceptCurrentDrag && root.hoveredSubfolderPath === ""
        }

        function updateDragTargetState(drag) {
            if (!backend) {
                root.hoveredSubfolderPath = ""
                canAcceptCurrentDrag = false
                return
            }
            var curDir = backend.currentPath
            if (curDir === "recent://") {
                root.hoveredSubfolderPath = ""
                canAcceptCurrentDrag = false
                return
            }

            var activeView = backend.viewMode === "details" ? fileListView : fileGridView
            var viewPt = root.mapToItem(activeView, drag.x, drag.y)
            var hoveredItem = activeView.itemAt(viewPt.x + activeView.contentX, viewPt.y + activeView.contentY)

            var subTarget = ""
            if (hoveredItem && hoveredItem.itemIsDir && hoveredItem.itemPath !== "") {
                subTarget = hoveredItem.itemPath
            }

            if (subTarget !== "" && springLoadTimer.targetFolder !== subTarget) {
                springLoadTimer.targetFolder = subTarget
                springLoadTimer.restart()
            } else if (subTarget === "") {
                springLoadTimer.stop()
                springLoadTimer.targetFolder = ""
            }

            // Edge Autoscroll during Drag
            var edgeMargin = Math.round(38 * Theme.scaleFactor)
            if (viewPt.y < edgeMargin && activeView.contentY > 0) {
                activeView.contentY = Math.max(0, activeView.contentY - 12)
            } else if (viewPt.y > activeView.height - edgeMargin && activeView.contentY < activeView.contentHeight - activeView.height) {
                activeView.contentY = Math.min(Math.max(0, activeView.contentHeight - activeView.height), activeView.contentY + 12)
            }

            var urls = root.extractDropUrls(drag)
            var destToCheck = subTarget !== "" ? subTarget : curDir
            var validSources = backend.filterValidDropSources(urls, destToCheck)

            if (validSources && validSources.length > 0) {
                root.hoveredSubfolderPath = subTarget
                canAcceptCurrentDrag = true
            } else {
                root.hoveredSubfolderPath = ""
                canAcceptCurrentDrag = false
            }
        }

        onEntered: function(drag) {
            if (backend && backend.currentPath === "favorites://") {
                canAcceptCurrentDrag = true
                return
            }
            updateDragTargetState(drag)
        }

        onPositionChanged: function(drag) {
            if (backend && backend.currentPath === "favorites://") {
                canAcceptCurrentDrag = true
                return
            }
            updateDragTargetState(drag)
        }

        Timer {
            id: springLoadTimer
            interval: 700
            repeat: false
            property string targetFolder: ""
            onTriggered: {
                if (backend && targetFolder !== "" && root.hoveredSubfolderPath === targetFolder) {
                    backend.navigateTo(targetFolder)
                    root.hoveredSubfolderPath = ""
                }
            }
        }

        onExited: {
            springLoadTimer.stop()
            springLoadTimer.targetFolder = ""
            root.hoveredSubfolderPath = ""
            canAcceptCurrentDrag = false
        }

        onDropped: function(drop) {
            springLoadTimer.stop()
            springLoadTimer.targetFolder = ""
            var subPath = root.hoveredSubfolderPath
            root.hoveredSubfolderPath = ""
            canAcceptCurrentDrag = false
            if (!backend) return

            var urls = root.extractDropUrls(drop)
            if (backend.currentPath === "favorites://") {
                for (var i = 0; i < urls.length; i++) {
                    var cleanU = urls[i].replace("file://", "")
                    backend.addToFavorites(cleanU)
                }
                drop.acceptProposedAction()
                return
            }

            var targetFolder = subPath !== "" ? subPath : backend.currentPath
            if (targetFolder === "recent://") return

            var valid = backend.filterValidDropSources(urls, targetFolder)
            if (valid && valid.length > 0 && root.appWindow) {
                var winPt = root.mapToItem(root.appWindow.contentItem, drop.x, drop.y)
                root.appWindow.requestSmartDrop(valid, targetFolder, winPt.x, winPt.y, drop.modifiers)
                drop.acceptProposedAction()
            }
        }
    }

    MouseArea {
        id: backgroundArea
        anchors.fill: parent
        enabled: backend ? backend.isMediaHubView : false
        acceptedButtons: Qt.LeftButton | Qt.RightButton
        onClicked: function(mouse) {
            if (!backend) return
            var swapped = backend.swapMouseButtons
            var isPrimary = swapped ? (mouse.button === Qt.RightButton) : (mouse.button === Qt.LeftButton)
            var isSecondary = swapped ? (mouse.button === Qt.LeftButton) : (mouse.button === Qt.RightButton)

            if (isPrimary) {
                backend.clearSelection()
            } else if (isSecondary) {
                backgroundMenu.popup()
            }
        }
    }

    ColumnLayout {
        anchors.fill: parent
        spacing: 0

        Rectangle {
            id: searchPanelContainer
            Layout.fillWidth: true
            Layout.fillHeight: true
            visible: backend ? (backend.isSearchVisible && (backend.searchQuery.trim() !== "" || (backend.searchResults && backend.searchResults.length > 0))) : false
            color: Theme.bgBase

            ColumnLayout {
                anchors.fill: parent
                spacing: 0

                // Search Results Header Bar
                Rectangle {
                    Layout.fillWidth: true
                    height: Math.round(38 * Theme.scaleFactor)
                    color: Theme.bgSurface

                    RowLayout {
                        anchors.fill: parent
                        anchors.leftMargin: 12
                        anchors.rightMargin: 10
                        spacing: 8

                        Text {
                            Layout.fillWidth: true
                            text: {
                                if (!backend) return "Search Results"
                                var cnt = backend.searchResults ? backend.searchResults.length : 0
                                var selCnt = backend.selectedPaths ? backend.selectedPaths.length : 0
                                var selTxt = selCnt > 1 ? ("  •  " + selCnt + " selected") : ""
                                return "🔍 Search Results (" + cnt + ") for \"" + backend.searchQuery + "\"" + selTxt
                            }
                            color: Theme.textPrimary
                            font.pixelSize: Theme.fontSizeSmall
                            font.bold: true
                            elide: Text.ElideRight
                        }

                        Rectangle {
                            implicitWidth: hideSrchRow.implicitWidth + 14
                            implicitHeight: Math.round(24 * Theme.scaleFactor)
                            radius: Theme.radiusSmall
                            color: hideSrchMouse.containsMouse ? Theme.bgHover : Theme.bgCard
                            border.color: Theme.borderDim
                            border.width: 1

                            RowLayout {
                                id: hideSrchRow
                                anchors.centerIn: parent
                                spacing: 4
                                Text {
                                    text: "← Hide (Keep Results)"
                                    color: Theme.textSecondary
                                    font.pixelSize: Math.round(9 * Theme.scaleFactor)
                                    font.bold: true
                                }
                            }
                            MouseArea {
                                id: hideSrchMouse
                                anchors.fill: parent
                                hoverEnabled: true
                                cursorShape: Qt.PointingHandCursor
                                onClicked: if (backend) backend.hideSearchOverlay()
                            }
                        }

                        Rectangle {
                            implicitWidth: clearSrchRow.implicitWidth + 14
                            implicitHeight: Math.round(24 * Theme.scaleFactor)
                            radius: Theme.radiusSmall
                            color: clearSrchMouse.containsMouse ? "#35f87171" : Theme.bgCard
                            border.color: "#55f87171"
                            border.width: 1

                            RowLayout {
                                id: clearSrchRow
                                anchors.centerIn: parent
                                spacing: 4
                                Text {
                                    text: "✕ Clear"
                                    color: Theme.textDanger
                                    font.pixelSize: Math.round(9 * Theme.scaleFactor)
                                    font.bold: true
                                }
                            }
                            MouseArea {
                                id: clearSrchMouse
                                anchors.fill: parent
                                hoverEnabled: true
                                cursorShape: Qt.PointingHandCursor
                                onClicked: if (backend) backend.clearSearch()
                            }
                        }
                    }

                    Rectangle {
                        anchors.bottom: parent.bottom
                        width: parent.width
                        height: 1
                        color: Theme.borderDim
                    }
                }

                Item {
                    Layout.fillWidth: true
                    Layout.fillHeight: true

                    Text {
                        anchors.centerIn: parent
                        visible: !backend || !backend.searchResults || backend.searchResults.length === 0
                        text: "No matching items found"
                        color: Theme.textTertiary
                        font.pixelSize: Theme.fontSizeMedium
                        font.bold: true
                    }

                    ListView {
                        id: searchListView
                        anchors.fill: parent
                        visible: backend && backend.searchResults ? backend.searchResults.length > 0 : false
                        model: backend ? backend.searchResults : []
                        clip: true
                        spacing: 2
                        focus: true

                        SmoothScroll { target: searchListView; orientation: Qt.Vertical }
                        ScrollBar.vertical: ScrollBar { policy: ScrollBar.AsNeeded }

                        delegate: Rectangle {
                            id: sRow
                            width: ListView.view.width - 12
                            x: 6
                            height: Math.round(42 * Theme.scaleFactor)
                            radius: Theme.radiusMedium
                            readonly property bool isSel: {
                                if (!backend || !modelData.path) return false
                                var sList = backend.selectedPaths
                                if (sList && sList.indexOf(modelData.path) !== -1) return true
                                return (backend.selectedItem && backend.selectedItem.path === modelData.path) ? true : false
                            }
                            color: isSel ? Theme.bgSelected : (sHover.containsMouse ? Theme.bgHover : "transparent")
                            border.color: isSel ? Theme.accent : "transparent"
                            border.width: isSel ? 1 : 0

                            RowLayout {
                                anchors.fill: parent
                                anchors.leftMargin: 12
                                anchors.rightMargin: 12
                                spacing: 12

                                Item {
                                    implicitWidth: Math.round(26 * Theme.scaleFactor)
                                    implicitHeight: Math.round(26 * Theme.scaleFactor)

                                    Image {
                                        id: sThumbImg
                                        anchors.fill: parent
                                        visible: !modelData.is_dir && ((modelData.thumb && modelData.thumb !== "") || (modelData.icon && (modelData.icon.indexOf("/") !== -1 || modelData.icon.indexOf(".") !== -1)))
                                        source: visible ? ((modelData.thumb && modelData.thumb !== "") ? ("file://" + modelData.thumb) : ("file://" + modelData.icon)) : ""
                                        fillMode: Image.PreserveAspectFit
                                        sourceSize.width: Math.round(width * Screen.devicePixelRatio * 1.5)
                                        sourceSize.height: Math.round(height * Screen.devicePixelRatio * 1.5)
                                        smooth: true
                                        mipmap: true
                                    }

                                    Text {
                                        anchors.centerIn: parent
                                        visible: !sThumbImg.visible
                                        text: modelData.icon ? modelData.icon : (modelData.is_dir ? "📁" : "📄")
                                        font.pixelSize: Theme.fontSizeIcon
                                    }
                                }

                                ColumnLayout {
                                    Layout.fillWidth: true
                                    spacing: 1
                                    Text {
                                        text: modelData.name
                                        color: Theme.textPrimary
                                        font.pixelSize: Theme.fontSizeNormal
                                        font.bold: true
                                        horizontalAlignment: Text.AlignLeft
                                        elide: Text.ElideRight
                                        Layout.fillWidth: true
                                    }
                                    Text {
                                        text: modelData.path
                                        color: Theme.textTertiary
                                        font.pixelSize: Theme.fontSizeSmall
                                        horizontalAlignment: Text.AlignLeft
                                        elide: Text.ElideMiddle
                                        Layout.fillWidth: true
                                    }
                                }

                                Rectangle {
                                    visible: modelData.is_dir
                                    implicitWidth: dirBadge.implicitWidth + 10
                                    implicitHeight: Math.round(18 * Theme.scaleFactor)
                                    radius: Theme.radiusSmall
                                    color: Theme.bgCard
                                    border.color: Theme.borderDim
                                    Text {
                                        id: dirBadge
                                        anchors.centerIn: parent
                                        text: "Folder"
                                        color: Theme.textSecondary
                                        font.pixelSize: Math.round(8.5 * Theme.scaleFactor)
                                        font.bold: true
                                    }
                                }

                                Text {
                                    visible: !modelData.is_dir && modelData.size !== undefined && modelData.size !== ""
                                    text: modelData.size || ""
                                    color: Theme.textSecondary
                                    font.pixelSize: Theme.fontSizeSmall
                                }
                            }

                            MouseArea {
                                id: sHover
                                anchors.fill: parent
                                hoverEnabled: true
                                preventStealing: true
                                acceptedButtons: Qt.LeftButton | Qt.RightButton | Qt.MiddleButton
                                property point pressPos: Qt.point(0, 0)
                                property bool isDragging: false

                                onPressed: function(mouse) {
                                    searchListView.forceActiveFocus()
                                    pressPos = Qt.point(mouse.x, mouse.y)
                                    isDragging = false
                                    if (!backend) return
                                    var swapped = backend.swapMouseButtons
                                    var isPrimary = swapped ? (mouse.button === Qt.RightButton) : (mouse.button === Qt.LeftButton)
                                    if (isPrimary && mouse.modifiers === Qt.NoModifier && !sRow.isSel) {
                                        backend.selectSearchItem(modelData.path, modelData.name, modelData.is_dir, modelData.size || "", modelData.modified || "", modelData.type || "", 0)
                                    }
                                }

                                onPositionChanged: function(mouse) {
                                    if (!backend || isDragging || !(mouse.buttons & Qt.LeftButton)) return
                                    var dx = Math.abs(mouse.x - pressPos.x)
                                    var dy = Math.abs(mouse.y - pressPos.y)
                                    if (dx > 8 || dy > 8) {
                                        isDragging = true
                                        backend.startSystemDrag(modelData.path, modelData.name, modelData.icon || "📄")
                                    }
                                }

                                onClicked: function(mouse) {
                                    if (!backend || isDragging) return
                                    var swapped = backend.swapMouseButtons
                                    var isSecondary = swapped ? (mouse.button === Qt.LeftButton) : (mouse.button === Qt.RightButton)
                                    if (mouse.button === Qt.MiddleButton && modelData.is_dir) {
                                        backend.addTab(modelData.path)
                                        return
                                    }
                                    if (isSecondary) {
                                        if (!sRow.isSel) {
                                            backend.selectSearchItem(modelData.path, modelData.name, modelData.is_dir, modelData.size || "", modelData.modified || "", modelData.type || "", 0)
                                        }
                                        dolphinMenu.targetPath = modelData.path
                                        dolphinMenu.targetName = modelData.name
                                        dolphinMenu.showPath = ""
                                        dolphinMenu.isDir = modelData.is_dir
                                        dolphinMenu.isSearchResult = true
                                        dolphinMenu.isAiringItem = false
                                        dolphinMenu.airingId = ""
                                        dolphinMenu.airingLinkedPath = ""
                                        dolphinMenu.popupSafe(sRow, mouse.x, mouse.y)
                                    } else {
                                        backend.selectSearchItem(modelData.path, modelData.name, modelData.is_dir, modelData.size || "", modelData.modified || "", modelData.type || "", mouse.modifiers)
                                    }
                                }

                                onDoubleClicked: function(mouse) {
                                    if (mouse.button === Qt.LeftButton && backend) {
                                        backend.openEntry(modelData.path)
                                    }
                                }
                            }
                        }
                    }
                }
            }
        }

        Item {
            Layout.fillWidth: true
            Layout.fillHeight: true
            visible: !searchPanelContainer.visible

            ColumnLayout {
                anchors.fill: parent
                spacing: 0

                Rectangle {
                    visible: backend ? backend.isStorageAnalyzerView : false
                    Layout.fillWidth: true
                    height: Math.round(46 * Theme.scaleFactor)
                    color: "#16202a"
                    border.color: "#4538bdf8"
                    border.width: 1

                    RowLayout {
                        anchors.fill: parent
                        anchors.leftMargin: 16
                        anchors.rightMargin: 16
                        spacing: 10

                        Text {
                            text: "📊  Storage Analyzer  •  Total Used: " + (backend ? backend.analyzerTotalSize : "0 B") + "  •  " + (backend ? backend.analyzerItemCount : 0) + " items (Sorted Largest First)"
                            color: Theme.textPrimary
                            font.pixelSize: Theme.fontSizeNormal
                            font.bold: true
                            horizontalAlignment: Text.AlignLeft
                            elide: Text.ElideRight
                            Layout.fillWidth: true
                        }

                        Button {
                            text: "↑ Up Folder"
                            onClicked: if (backend) backend.goUp()
                            contentItem: Text {
                                text: parent.text
                                color: Theme.textPrimary
                                font.bold: true
                                font.pixelSize: Theme.fontSizeSmall
                                horizontalAlignment: Text.AlignHCenter
                            }
                            background: Rectangle {
                                implicitWidth: Math.round(95 * Theme.scaleFactor)
                                implicitHeight: Math.round(28 * Theme.scaleFactor)
                                radius: Theme.radiusSmall
                                color: parent.hovered ? Theme.bgHover : Theme.bgSurface
                                border.color: Theme.borderDim
                            }
                        }

                        Button {
                            text: "📂 Open Normal View"
                            onClicked: {
                                if (!backend) return
                                var raw = backend.currentPath.replace("analyzer://", "")
                                backend.navigateTo(raw)
                            }
                            contentItem: Text {
                                text: parent.text
                                color: "#ffffff"
                                font.bold: true
                                font.pixelSize: Theme.fontSizeSmall
                                horizontalAlignment: Text.AlignHCenter
                            }
                            background: Rectangle {
                                implicitWidth: Math.round(135 * Theme.scaleFactor)
                                implicitHeight: Math.round(28 * Theme.scaleFactor)
                                radius: Theme.radiusSmall
                                color: parent.hovered ? Theme.accentHover : Theme.accent
                            }
                        }
                    }
                }

                Rectangle {
                    visible: backend ? backend.isTrashView : false
                    Layout.fillWidth: true
                    height: Math.round(46 * Theme.scaleFactor)
                    color: "#1f181b"
                    border.color: "#45f87171"
                    border.width: 1

                    RowLayout {
                        anchors.fill: parent
                        anchors.leftMargin: 16
                        anchors.rightMargin: 16
                        spacing: 10

                        Text {
                            text: "🗑️  TrashTotal Size: " + (backend ? backend.trashTotalSize : "0 B") + "  •  " + (backend ? backend.trashItemCount : 0) + " item(s)"
                            color: Theme.textPrimary
                            font.pixelSize: Theme.fontSizeNormal
                            font.bold: true
                            elide: Text.ElideRight
                            Layout.fillWidth: true
                        }

                        Button {
                            text: "↩ Restore Selected"
                            enabled: backend ? (backend.selectedPaths.length > 0 || (backend.selectedItem && backend.selectedItem.path !== undefined && backend.selectedItem.path !== "")) : false
                            onClicked: if (backend) backend.restoreFromTrash("")
                            contentItem: Text {
                                text: parent.text
                                color: parent.enabled ? "#ffffff" : Theme.textTertiary
                                font.bold: true
                                font.pixelSize: Theme.fontSizeSmall
                                horizontalAlignment: Text.AlignHCenter
                            }
                            background: Rectangle {
                                implicitWidth: Math.round(135 * Theme.scaleFactor)
                                implicitHeight: Math.round(30 * Theme.scaleFactor)
                                radius: Theme.radiusSmall
                                color: parent.enabled ? (parent.hovered ? Theme.accentHover : Theme.accent) : Theme.bgCard
                            }
                        }

                        Button {
                            text: "🔥 Delete Selected"
                            enabled: backend ? (backend.selectedPaths.length > 0 || (backend.selectedItem && backend.selectedItem.path !== undefined && backend.selectedItem.path !== "")) : false
                            onClicked: root.promptPermanentDelete("", false)
                            contentItem: Text {
                                text: parent.text
                                color: parent.enabled ? "#ffffff" : Theme.textTertiary
                                font.bold: true
                                font.pixelSize: Theme.fontSizeSmall
                                horizontalAlignment: Text.AlignHCenter
                            }
                            background: Rectangle {
                                implicitWidth: Math.round(135 * Theme.scaleFactor)
                                implicitHeight: Math.round(30 * Theme.scaleFactor)
                                radius: Theme.radiusSmall
                                color: parent.enabled ? (parent.hovered ? "#dc2626" : "#b91c1c") : Theme.bgCard
                            }
                        }

                        Button {
                            text: "🧹 Empty Trash"
                            enabled: backend ? (backend.trashItemCount > 0) : false
                            onClicked: root.promptPermanentDelete("", true)
                            contentItem: Text {
                                text: parent.text
                                color: parent.enabled ? Theme.textDanger : Theme.textTertiary
                                font.bold: true
                                font.pixelSize: Theme.fontSizeSmall
                                horizontalAlignment: Text.AlignHCenter
                            }
                            background: Rectangle {
                                implicitWidth: Math.round(115 * Theme.scaleFactor)
                                implicitHeight: Math.round(30 * Theme.scaleFactor)
                                radius: Theme.radiusSmall
                                color: parent.hovered ? "#25f87171" : Theme.bgSurface
                                border.color: parent.enabled ? "#66f87171" : Theme.borderDim
                            }
                        }
                    }
                }

                Rectangle {
                    Layout.fillWidth: true
                    height: Math.round(32 * Theme.scaleFactor)
                    color: Theme.bgSurface
                    visible: backend ? (backend.viewMode === "details" && !backend.isMediaHubView) : true

                    Rectangle {
                        anchors.bottom: parent.bottom
                        width: parent.width
                        height: 1
                        color: Theme.borderDim
                    }

                    RowLayout {
                        anchors.fill: parent
                        anchors.leftMargin: 16
                        anchors.rightMargin: 16
                        spacing: 12

                        Text {
                            Layout.fillWidth: true
                            text: "Name" + ((backend && backend.sortBy === "name") ? (backend.sortAscending ? " ▲" : " ▼") : "")
                            color: Theme.textTertiary
                            font.pixelSize: Theme.fontSizeSmall
                            font.bold: true
                            elide: Text.ElideRight

                            MouseArea {
                                anchors.fill: parent
                                cursorShape: Qt.PointingHandCursor
                                onClicked: if (backend) backend.setSort("name")
                            }
                        }

                        Text {
                            visible: root.showModifiedCol
                            Layout.preferredWidth: Math.round(135 * Theme.scaleFactor)
                            text: "Date modified" + ((backend && backend.sortBy === "modified") ? (backend.sortAscending ? " ▲" : " ▼") : "")
                            color: Theme.textTertiary
                            font.pixelSize: Theme.fontSizeSmall
                            font.bold: true
                            elide: Text.ElideRight

                            MouseArea {
                                anchors.fill: parent
                                cursorShape: Qt.PointingHandCursor
                                onClicked: if (backend) backend.setSort("modified")
                            }
                        }

                        Text {
                            visible: root.showSizeCol
                            Layout.preferredWidth: Math.round(80 * Theme.scaleFactor)
                            text: "Size" + ((backend && backend.sortBy === "size") ? (backend.sortAscending ? " ▲" : " ▼") : "")
                            horizontalAlignment: Text.AlignRight
                            color: Theme.textTertiary
                            font.pixelSize: Theme.fontSizeSmall
                            font.bold: true
                            elide: Text.ElideRight

                            MouseArea {
                                anchors.fill: parent
                                cursorShape: Qt.PointingHandCursor
                                onClicked: backend.setSort("size")
                            }
                        }
                    }
                }

                // SEASON SELECTOR BAR IN STANDARD FILE BROWSER (Only when > 1 non-empty season)
                Rectangle {
                    visible: backend && !backend.isMediaHubView && backend.availableSeasons && backend.availableSeasons.length > 1
                    Layout.fillWidth: true
                    implicitHeight: Math.round(38 * Theme.scaleFactor)
                    color: Theme.bgSurface

                    Rectangle {
                        anchors.bottom: parent.bottom
                        width: parent.width
                        height: 1
                        color: Theme.borderDim
                    }

                    Flickable {
                        anchors.fill: parent
                        anchors.leftMargin: 12
                        anchors.rightMargin: 12
                        contentWidth: browserSeasonRow.implicitWidth
                        contentHeight: height
                        clip: true
                        boundsBehavior: Flickable.StopAtBounds

                        RowLayout {
                            id: browserSeasonRow
                            height: parent.height
                            spacing: 6

                            Repeater {
                                model: backend ? backend.availableSeasons : []
                                delegate: Rectangle {
                                    readonly property bool isCurrSeason: backend ? (backend.selectedSeason === modelData.season) : false
                                    implicitHeight: Math.round(26 * Theme.scaleFactor)
                                    implicitWidth: brSeasonTxt.implicitWidth + 18
                                    radius: height / 2
                                    color: isCurrSeason ? Theme.accent : (brSeasonMouse.containsMouse ? Theme.bgHover : Theme.bgCard)
                                    border.color: isCurrSeason ? Theme.accentHover : Theme.borderDim
                                    border.width: 1

                                    Text {
                                        id: brSeasonTxt
                                        anchors.centerIn: parent
                                        text: modelData.label + " (" + modelData.count + ")"
                                        color: parent.isCurrSeason ? "#ffffff" : Theme.textSecondary
                                        font.pixelSize: Theme.fontSizeSmall
                                        font.bold: parent.isCurrSeason
                                    }

                                    MouseArea {
                                        id: brSeasonMouse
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

                Item {
                    id: viewStackContainer
                    Layout.fillWidth: true
                    Layout.fillHeight: true

                    Flickable {
                        id: mediaHubFlick
                        anchors.fill: parent
                        visible: backend ? backend.isMediaHubView : false
                        contentWidth: width
                        contentHeight: hubMainCol.implicitHeight + Math.round(36 * Theme.scaleFactor)
                        clip: true
                        interactive: !hubFlickScrollBar.pressed
                        boundsBehavior: Flickable.StopAtBounds
                        pixelAligned: false

                        ScrollBar.vertical: ScrollBar {
                            id: hubFlickScrollBar
                            policy: ScrollBar.AsNeeded
                            minimumSize: 0.08
                        }
                        SmoothScroll { target: mediaHubFlick; orientation: Qt.Vertical }

                        ColumnLayout {
                            id: hubMainCol
                            width: mediaHubFlick.width - Math.round(28 * Theme.scaleFactor)
                            x: Math.round(14 * Theme.scaleFactor)
                            y: Math.round(12 * Theme.scaleFactor)
                            spacing: Math.round(22 * Theme.scaleFactor)

                            Rectangle {
                                Layout.fillWidth: true
                                implicitHeight: Math.round(58 * Theme.scaleFactor)
                                radius: Theme.radiusLarge
                                gradient: Gradient {
                                    GradientStop { position: 0.0; color: "#280078d4" }
                                    GradientStop { position: 1.0; color: "#141e293b" }
                                }
                                border.color: (backend && backend.anonymousMode) ? "#f59e0b" : "#450078d4"
                                border.width: 1

                                RowLayout {
                                    anchors.fill: parent
                                    anchors.leftMargin: 16
                                    anchors.rightMargin: 16
                                    spacing: 12

                                    Text {
                                        text: (backend && backend.anonymousMode) ? "🕵️" : "🎬"
                                        font.pixelSize: Math.round(24 * Theme.scaleFactor)
                                    }

                                    ColumnLayout {
                                        Layout.fillWidth: true
                                        spacing: 2
                                        RowLayout {
                                            spacing: 8
                                            Text {
                                                text: "Media Hub"
                                                color: Theme.textPrimary
                                                font.pixelSize: Theme.fontSizeTitle
                                                font.bold: true
                                            }
                                            Rectangle {
                                                visible: backend ? backend.anonymousMode : false
                                                implicitWidth: anonHubBadge.implicitWidth + 10
                                                implicitHeight: Math.round(18 * Theme.scaleFactor)
                                                radius: Theme.radiusSmall
                                                color: "#33f59e0b"
                                                border.color: "#f59e0b"
                                                Text {
                                                    id: anonHubBadge
                                                    anchors.centerIn: parent
                                                    text: "ANONYMOUS MODE ACTIVE (Shift+A)"
                                                    color: "#fbbf24"
                                                    font.pixelSize: Math.round(8.5 * Theme.scaleFactor)
                                                    font.bold: true
                                                }
                                            }
                                        }
                                        Text {
                                            text: "Smart links directly connected to your local media files & Jellyfin progress"
                                            color: Theme.textSecondary
                                            font.pixelSize: Theme.fontSizeSmall
                                            elide: Text.ElideRight
                                            Layout.fillWidth: true
                                        }
                                    }

                                    RowLayout {
                                        spacing: 8

                                        Button {
                                            text: "⚙️ Media Settings"
                                            onClicked: if (root.appWindow) root.appWindow.openSettings(true)
                                            contentItem: Text {
                                                text: parent.text
                                                color: "#ffffff"
                                                font.bold: true
                                                font.pixelSize: Theme.fontSizeSmall
                                                horizontalAlignment: Text.AlignHCenter
                                            }
                                            background: Rectangle {
                                                implicitWidth: Math.round(120 * Theme.scaleFactor)
                                                implicitHeight: Math.round(30 * Theme.scaleFactor)
                                                radius: Theme.radiusMedium
                                                color: parent.hovered ? Qt.rgba(Theme.mhAccent.r, Theme.mhAccent.g, Theme.mhAccent.b, 0.4) : Qt.rgba(Theme.mhAccent.r, Theme.mhAccent.g, Theme.mhAccent.b, 0.22)
                                                border.color: Theme.mhAccent
                                                border.width: 1
                                            }
                                        }

                                        Button {
                                            text: "🔄 Sync Hub"
                                            onClicked: if (backend) backend.syncJellyfinAndRefresh()
                                            contentItem: Text {
                                                text: parent.text
                                                color: "#ffffff"
                                                font.bold: true
                                                font.pixelSize: Theme.fontSizeSmall
                                                horizontalAlignment: Text.AlignHCenter
                                            }
                                            background: Rectangle {
                                                implicitWidth: Math.round(92 * Theme.scaleFactor)
                                                implicitHeight: Math.round(30 * Theme.scaleFactor)
                                                radius: Theme.radiusMedium
                                                color: parent.hovered ? Theme.accentHover : Theme.accent
                                            }
                                        }
                                    }
                                }
                            }

                            Rectangle {
                                visible: (!backend || !backend.mediaHubSections || backend.mediaHubSections.length === 0)
                                Layout.fillWidth: true
                                implicitHeight: Math.round(140 * Theme.scaleFactor)
                                radius: Theme.radiusLarge
                                color: Theme.bgCard
                                border.color: Theme.borderDim

                                Text {
                                    anchors.centerIn: parent
                                    text: "No visible Media Hub rows enabled. You can enable or reorder rows in Settings → Media Library & HDR."
                                    color: Theme.textTertiary
                                    font.pixelSize: Theme.fontSizeNormal
                                }
                            }

                            Repeater {
                                model: backend ? backend.mediaHubModel : null
                                delegate: ColumnLayout {
                                    id: sectionBlock
                                    Layout.fillWidth: true
                                    spacing: Math.round(10 * Theme.scaleFactor)

                                    required property string section_id
                                    required property string title
                                    required property string subtitle
                                    required property int item_count
                                    required property var cards_model
                                    required property bool has_movie_poster

                                    readonly property bool isWideCardRow: sectionBlock.section_id === "continue_watching" || sectionBlock.section_id === "next_up"
                                    readonly property bool expandRowForMoviePoster: (sectionBlock.section_id === "continue_watching" || sectionBlock.section_id === "next_up") && sectionBlock.has_movie_poster

                                    RowLayout {
                                        Layout.fillWidth: true
                                        spacing: 10

                                        Text {
                                            text: sectionBlock.title
                                            color: Theme.textPrimary
                                            font.pixelSize: Theme.fontSizeTitle
                                            font.bold: true
                                        }

                                        Rectangle {
                                            implicitWidth: cntTxt.implicitWidth + 10
                                            implicitHeight: Math.round(18 * Theme.scaleFactor)
                                            radius: Theme.radiusSmall
                                            color: Theme.bgCard
                                            border.color: Theme.borderDim
                                            Text {
                                                id: cntTxt
                                                anchors.centerIn: parent
                                                text: String(sectionBlock.item_count)
                                                color: Theme.textSecondary
                                                font.pixelSize: Math.round(9 * Theme.scaleFactor)
                                                font.bold: true
                                            }
                                        }

                                        Text {
                                            Layout.fillWidth: true
                                            text: sectionBlock.subtitle || ""
                                            color: Theme.textTertiary
                                            font.pixelSize: Theme.fontSizeSmall
                                            elide: Text.ElideRight
                                        }
                                    }

                                    Rectangle {
                                        visible: sectionBlock.item_count === 0
                                        Layout.fillWidth: true
                                        height: Math.round(78 * Theme.scaleFactor)
                                        radius: Theme.radiusMedium
                                        color: Theme.bgSurface
                                        border.color: Theme.borderDim

                                        Text {
                                            anchors.centerIn: parent
                                            text: "No items in this row right now."
                                            color: Theme.textTertiary
                                            font.pixelSize: Theme.fontSizeSmall
                                        }
                                    }

                                    ListView {
                                        id: rowHorizList
                                        visible: sectionBlock.item_count > 0
                                        Layout.fillWidth: true
                                        height: Math.round(((sectionBlock.isWideCardRow && !sectionBlock.expandRowForMoviePoster) ? 186 : 246) * Theme.scaleFactor)
                                        orientation: ListView.Horizontal
                                        spacing: Math.round(12 * Theme.scaleFactor)
                                        clip: true
                                        boundsBehavior: Flickable.StopAtBounds
                                        pixelAligned: false
                                        reuseItems: false
                                        cacheBuffer: 3000
                                        model: sectionBlock.cards_model
                                        SmoothScroll { target: rowHorizList; orientation: Qt.Horizontal }

                                        delegate: Rectangle {
                                            id: hubCard
                                            readonly property bool isMovieInWideRow: sectionBlock.section_id === "continue_watching" && Boolean(model.is_movie_item)
                                            readonly property bool isWideCard: sectionBlock.isWideCardRow && !isMovieInWideRow
                                            width: Math.round((isWideCard ? 236 : 154) * Theme.scaleFactor)
                                            height: Math.round((isWideCard ? 182 : 242) * Theme.scaleFactor)
                                            anchors.verticalCenter: parent ? parent.verticalCenter : undefined
                                            radius: Theme.radiusLarge
                                            readonly property bool isCardSel: {
                                                if (!backend || !model.path) return false
                                                var sList = backend.selectedPaths
                                                if (sList && sList.indexOf(model.path) !== -1) return true
                                                return (backend.selectedItem && backend.selectedItem.path === model.path) ? true : false
                                            }
                                            color: isCardSel ? "#240078d4" : ((hubCardMouse.containsMouse || subShowLinkMouse.containsMouse) ? "#12ffffff" : "transparent")
                                            border.color: isCardSel ? Theme.accent : "transparent"
                                            border.width: isCardSel ? 1 : 0

                                            MouseArea {
                                                id: hubCardMouse
                                                anchors.fill: parent
                                                z: 0
                                                hoverEnabled: true
                                                acceptedButtons: Qt.LeftButton | Qt.RightButton | Qt.MiddleButton
                                                cursorShape: Qt.PointingHandCursor

                                                onPressed: function(mouse) {
                                                    if (!backend || !model.path) return
                                                    var swapped = backend.swapMouseButtons
                                                    var isPrimary = swapped ? (mouse.button === Qt.RightButton) : (mouse.button === Qt.LeftButton)
                                                    if (isPrimary && mouse.modifiers === Qt.NoModifier && !hubCard.isCardSel) {
                                                        backend.selectItem(
                                                            model.path || "",
                                                            model.name || "",
                                                            Boolean(model.is_dir),
                                                            model.size || "",
                                                            model.modified || "",
                                                            model.type || "",
                                                            0
                                                        )
                                                    }
                                                }

                                                onClicked: function(mouse) {
                                                    if (!backend || !model.path) return
                                                    if (mouse.button === Qt.MiddleButton) {
                                                        if (model.is_dir) {
                                                            backend.addTab(model.path)
                                                        } else if (!model.is_airing_card) {
                                                            backend.goToParentFolder(model.path)
                                                        }
                                                        return
                                                    }
                                                    var swapped = backend.swapMouseButtons
                                                    var isSecondary = swapped ? (mouse.button === Qt.LeftButton) : (mouse.button === Qt.RightButton)

                                                    backend.selectItem(
                                                        model.path || "",
                                                        model.name || "",
                                                        Boolean(model.is_dir),
                                                        model.size || "",
                                                        model.modified || "",
                                                        model.type || "",
                                                        mouse.modifiers
                                                    )

                                                    if (isSecondary) {
                                                        dolphinMenu.targetPath = model.path || ""
                                                        dolphinMenu.targetName = model.name || ""
                                                        dolphinMenu.showPath = model.show_path || ""
                                                        dolphinMenu.isDir = Boolean(model.is_dir)
                                                        dolphinMenu.isSearchResult = false
                                                        dolphinMenu.isAiringItem = Boolean(model.is_airing_card)
                                                        dolphinMenu.airingId = model.airing_id || ""
                                                        dolphinMenu.airingLinkedPath = model.linked_path || ""
                                                        dolphinMenu.popupSafe(hubCard, mouse.x, mouse.y)
                                                    }
                                                }

                                                onDoubleClicked: function(mouse) {
                                                    if (!backend || !model.path) return
                                                    var swapped = backend.swapMouseButtons
                                                    var isPrimary = swapped ? (mouse.button === Qt.RightButton) : (mouse.button === Qt.LeftButton)
                                                    if (isPrimary) {
                                                        backend.openEntry(model.path)
                                                    }
                                                }
                                            }

                                            ColumnLayout {
                                                anchors.fill: parent
                                                anchors.margins: 4
                                                spacing: 6
                                                z: 10

                                                Item {
                                                    id: posterViewport
                                                    Layout.fillWidth: true
                                                    Layout.fillHeight: true

                                                    Image {
                                                        id: hubPosterImg
                                                        anchors.centerIn: parent
                                                        width: parent.width
                                                        height: parent.height
                                                        visible: model.art_source !== ""
                                                        source: model.art_source
                                                        fillMode: Image.PreserveAspectFit
                                                        asynchronous: true
                                                        cache: true
                                                        smooth: true
                                                        mipmap: true
                                                    }

                                                    Rectangle {
                                                        visible: model.art_source === ""
                                                        width: parent.width * 0.84
                                                        height: parent.height * 0.92
                                                        anchors.centerIn: parent
                                                        radius: Math.round(10 * Theme.scaleFactor)
                                                        color: Theme.bgSurface
                                                        border.color: "#26ffffff"
                                                        border.width: 1

                                                        Text {
                                                            anchors.centerIn: parent
                                                            text: model.is_dir ? "📺" : "🎬"
                                                            font.pixelSize: Math.round(34 * Theme.scaleFactor)
                                                        }
                                                    }

                                                    Rectangle {
                                                        id: posterOverlayFrame
                                                        anchors.centerIn: hubPosterImg
                                                        width: hubPosterImg.paintedWidth > 0 ? hubPosterImg.paintedWidth : ( parent.width * 0.86 )
                                                        height: hubPosterImg.paintedHeight > 0 ? hubPosterImg.paintedHeight : ( parent.height * 0.94 )
                                                        radius: Math.round(10 * Theme.scaleFactor)
                                                        color: "transparent"
                                                        border.color: hubCard.isCardSel ? Theme.accent : (hubCardMouse.containsMouse ? "#45ffffff" : "#1affffff")
                                                        border.width: 1

                                                        Rectangle {
                                                            visible: model.badge !== undefined && model.badge !== ""
                                                            anchors.left: parent.left
                                                            anchors.top: parent.top
                                                            anchors.margins: 6
                                                            implicitWidth: Math.min(parent.width - 12, badgeLbl.implicitWidth + 12)
                                                            implicitHeight: Math.round(19 * Theme.scaleFactor)
                                                            radius: height / 2
                                                            color: "#dd0f172a"
                                                            border.color: Qt.rgba(Theme.accent.r, Theme.accent.g, Theme.accent.b, 0.4)
                                                            border.width: 1

                                                            Text {
                                                                id: badgeLbl
                                                                anchors.centerIn: parent
                                                                width: parent.width - 8
                                                                text: model.badge || ""
                                                                color: Theme.accent
                                                                font.pixelSize: Math.round(8.2 * Theme.scaleFactor)
                                                                font.bold: true
                                                                elide: Text.ElideRight
                                                                horizontalAlignment: Text.AlignHCenter
                                                            }
                                                        }

                                                        RowLayout {
                                                            anchors.right: parent.right
                                                            anchors.top: parent.top
                                                            anchors.margins: 6
                                                            spacing: 4
                                                            z: 12

                                                            Rectangle {
                                                                visible: model.is_new === true && !model.is_watched && !model.is_airing_card
                                                                implicitWidth: hubNewTxt.implicitWidth + 8
                                                                implicitHeight: Math.round(15 * Theme.scaleFactor)
                                                                radius: Theme.radiusSmall
                                                                color: "#d9451a03"
                                                                border.color: "#f59e0b"
                                                                border.width: 1

                                                                Text {
                                                                    id: hubNewTxt
                                                                    anchors.centerIn: parent
                                                                    text: "NEW"
                                                                    color: "#fbbf24"
                                                                    font.pixelSize: Math.round(7.5 * Theme.scaleFactor)
                                                                    font.bold: true
                                                                }
                                                            }

                                                            Rectangle {
                                                                visible: model.is_hdr === true
                                                                implicitWidth: hubHdrTxt.implicitWidth + 8
                                                                implicitHeight: Math.round(15 * Theme.scaleFactor)
                                                                radius: Math.round(3 * Theme.scaleFactor)
                                                                color: "#d91e293b"
                                                                border.color: "#e2e8f0"
                                                                border.width: 1

                                                                Text {
                                                                    id: hubHdrTxt
                                                                    anchors.centerIn: parent
                                                                    text: "HDR"
                                                                    color: "#f8fafc"
                                                                    font.pixelSize: Math.round(7.5 * Theme.scaleFactor)
                                                                    font.bold: true
                                                                }
                                                            }
                                                        }

                                                        Rectangle {
                                                            visible: model.is_recently_added_card === true && model.is_watched === true
                                                            anchors.fill: parent
                                                            radius: parent.radius
                                                            color: "#aa09090d"

                                                            Rectangle {
                                                                anchors.centerIn: parent
                                                                implicitWidth: watchedTypography.implicitWidth + Math.round(20 * Theme.scaleFactor)
                                                                implicitHeight: Math.round(28 * Theme.scaleFactor)
                                                                radius: Math.round(6 * Theme.scaleFactor)
                                                                color: "#40000000"
                                                                border.color: "#ccffffff"
                                                                border.width: 1.2

                                                                Text {
                                                                    id: watchedTypography
                                                                    anchors.centerIn: parent
                                                                    text: "WATCHED"
                                                                    color: "#ffffff"
                                                                    font.pixelSize: Math.round(11 * Theme.scaleFactor)
                                                                    font.bold: true
                                                                    font.letterSpacing: 2.4
                                                                }
                                                            }
                                                        }

                                                        Rectangle {
                                                            visible: model.is_airing_card === true && model.linked_path !== undefined && model.linked_path !== ""
                                                            anchors.left: parent.left
                                                            anchors.bottom: parent.bottom
                                                            anchors.leftMargin: 6
                                                            anchors.bottomMargin: 15
                                                            implicitWidth: linkedBadgeTxt.implicitWidth + 10
                                                            implicitHeight: Math.round(16 * Theme.scaleFactor)
                                                            radius: height / 2
                                                            color: "#d9064e3b"
                                                            border.color: "#10b981"
                                                            border.width: 1

                                                            Text {
                                                                id: linkedBadgeTxt
                                                                anchors.centerIn: parent
                                                                text: "🔗 Linked"
                                                                color: "#6ee7b7"
                                                                font.pixelSize: Math.round(7.5 * Theme.scaleFactor)
                                                                font.bold: true
                                                            }
                                                        }

                                                        Rectangle {
                                                            visible: model.is_airing_card === true && (hubCardMouse.containsMouse || decEpMouse.containsMouse || incEpMouse.containsMouse || hubCard.isCardSel)
                                                            anchors.right: parent.right
                                                            anchors.bottom: parent.bottom
                                                            anchors.rightMargin: 6
                                                            anchors.bottomMargin: 14
                                                            z: 20
                                                            width: Math.round(68 * Theme.scaleFactor)
                                                            height: Math.round(22 * Theme.scaleFactor)
                                                            radius: height / 2
                                                            color: "#e6111827"
                                                            border.color: "#8838bdf8"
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
                                                                    color: decEpMouse.containsMouse ? "#45f87171" : "transparent"
                                                                    Text {
                                                                        anchors.centerIn: parent
                                                                        text: "−"
                                                                        color: "#f8fafc"
                                                                        font.pixelSize: Math.round(11 * Theme.scaleFactor)
                                                                        font.bold: true
                                                                    }
                                                                    MouseArea {
                                                                        id: decEpMouse
                                                                        anchors.fill: parent
                                                                        hoverEnabled: true
                                                                        cursorShape: Qt.PointingHandCursor
                                                                        onClicked: {
                                                                            if (backend && model.airing_id) {
                                                                                backend.adjustAiringEpisode(model.airing_id, -1)
                                                                            }
                                                                        }
                                                                    }
                                                                }

                                                                Rectangle {
                                                                    width: 1
                                                                    Layout.fillHeight: true
                                                                    Layout.topMargin: 4
                                                                    Layout.bottomMargin: 4
                                                                    color: "#35ffffff"
                                                                }

                                                                Rectangle {
                                                                    Layout.fillWidth: true
                                                                    Layout.fillHeight: true
                                                                    radius: height / 2
                                                                    color: incEpMouse.containsMouse ? "#4510b981" : "transparent"
                                                                    Text {
                                                                        anchors.centerIn: parent
                                                                        text: "＋"
                                                                        color: "#34d399"
                                                                        font.pixelSize: Math.round(10 * Theme.scaleFactor)
                                                                        font.bold: true
                                                                    }
                                                                    MouseArea {
                                                                        id: incEpMouse
                                                                        anchors.fill: parent
                                                                        hoverEnabled: true
                                                                        cursorShape: Qt.PointingHandCursor
                                                                        onClicked: {
                                                                            if (backend && model.airing_id) {
                                                                                backend.adjustAiringEpisode(model.airing_id, 1)
                                                                            }
                                                                        }
                                                                    }
                                                                }
                                                            }
                                                        }

                                                        Rectangle {
                                                            visible: model.progress !== undefined && model.progress > 0.005
                                                            anchors.left: parent.left
                                                            anchors.right: parent.right
                                                            anchors.bottom: parent.bottom
                                                            anchors.leftMargin: 8
                                                            anchors.rightMargin: 8
                                                            anchors.bottomMargin: 7
                                                            height: Math.round(5.5 * Theme.scaleFactor)
                                                            radius: height / 2
                                                            color: "#8809090b"
                                                            border.color: "#28ffffff"
                                                            border.width: 1
                                                            clip: true

                                                            Rectangle {
                                                                width: Math.max(parent.height, parent.width * Math.min(1.0, Math.max(0.0, model.progress)))
                                                                height: parent.height
                                                                radius: height / 2
                                                                gradient: Gradient {
                                                                    orientation: Gradient.Horizontal
                                                                    GradientStop { position: 0.0; color: model.is_watched ? "#10b981" : Theme.accent }
                                                                    GradientStop { position: 1.0; color: model.is_watched ? "#34d399" : Theme.accent }
                                                                }
                                                                Behavior on width { NumberAnimation { duration: 140; easing.type: Easing.OutCubic } }
                                                            }
                                                        }
                                                    }
                                                }

                                                ColumnLayout {
                                                    Layout.fillWidth: true
                                                    spacing: 1

                                                    Text {
                                                        Layout.fillWidth: true
                                                        text: model.display_title || model.name
                                                        color: Theme.textPrimary
                                                        font.pixelSize: Theme.fontSizeSmall
                                                        font.bold: true
                                                        horizontalAlignment: Text.AlignHCenter
                                                        elide: Text.ElideRight
                                                    }

                                                    Rectangle {
                                                        Layout.fillWidth: true
                                                        implicitHeight: subShowLinkTxt.implicitHeight + Math.round(4 * Theme.scaleFactor)
                                                        radius: Theme.radiusSmall
                                                        readonly property bool hasShowLink: !model.is_airing_card && model.show_path !== undefined && model.show_path !== ""
                                                        color: (subShowLinkMouse.containsMouse && hasShowLink) ? "#280078d4" : "transparent"

                                                        Text {
                                                            id: subShowLinkTxt
                                                            anchors.left: parent.left
                                                            anchors.right: parent.right
                                                            anchors.verticalCenter: parent.verticalCenter
                                                            text: model.subtitle || model.name
                                                            color: model.is_airing_card === true
                                                                   ? (model.is_going_tight === true ? "#34d399" : "#fbbf24")
                                                                   : (subShowLinkMouse.containsMouse && parent.hasShowLink ? Theme.accent : Theme.textSecondary)
                                                            font.bold: model.is_airing_card === true || parent.hasShowLink
                                                            font.underline: subShowLinkMouse.containsMouse && parent.hasShowLink
                                                            font.pixelSize: Math.round(8.8 * Theme.scaleFactor)
                                                            horizontalAlignment: Text.AlignHCenter
                                                            elide: Text.ElideMiddle
                                                        }

                                                        MouseArea {
                                                            id: subShowLinkMouse
                                                            anchors.fill: parent
                                                            enabled: parent.hasShowLink
                                                            hoverEnabled: parent.hasShowLink
                                                            acceptedButtons: Qt.LeftButton
                                                            cursorShape: parent.hasShowLink ? Qt.PointingHandCursor : Qt.ArrowCursor
                                                            onClicked: function(mouse) {
                                                                mouse.accepted = true
                                                                if (backend && model.show_path) {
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

                    ListView {
                        id: fileListView
                        anchors.fill: parent
                        visible: backend ? (backend.viewMode === "details" && !backend.isMediaHubView) : true
                        model: visible && backend ? backend.files : null
                        clip: true
                        interactive: false
                        currentIndex: -1
                        highlightFollowsCurrentItem: false
                        keyNavigationWraps: false
                        flickableDirection: Flickable.VerticalFlick
                        boundsBehavior: Flickable.StopAtBounds
                        pixelAligned: true
                        reuseItems: false
                        cacheBuffer: 720
                        focus: true

                        function probeVisibleListRange() {
                            if (!backend || !fileListView.visible || fileListView.count <= 0 || fileListView.height <= 0) return
                            var vH = fileListView.height
                            var startY = Math.max(0, fileListView.contentY)
                            var rowH = Math.max(1, fileListView.uniformRowHeight)

                            var firstScreenIdx = Math.max(0, Math.floor(startY / rowH))
                            var lastScreenIdx = Math.min(fileListView.count - 1, Math.ceil((startY + vH) / rowH))

                            var windowStartY = Math.max(0, startY - vH)
                            var windowEndY = startY + vH * 2
                            var firstWindowIdx = Math.max(0, Math.floor(windowStartY / rowH))
                            var lastWindowIdx = Math.min(fileListView.count - 1, Math.ceil(windowEndY / rowH))

                            backend.ensureVisibleRangePreviews(firstScreenIdx, lastScreenIdx, firstWindowIdx, lastWindowIdx)
                        }

                        onCountChanged: {
                            if (backend && (!backend.selectedPaths || backend.selectedPaths.length === 0)) {
                                fileListView.currentIndex = -1
                            }
                            listViewportProbeTimer.restart()
                        }
                        onVisibleChanged: if (visible) listViewportProbeTimer.restart()
                        onHeightChanged: if (visible) listViewportProbeTimer.restart()
                        onContentYChanged: {
                            root.saveScrollForCurrentDir()
                            if (!fileListView.moving) {
                                listViewportProbeTimer.restart()
                            } else {
                                listFastScrollDebounce.restart()
                            }
                        }

                        Timer {
                            id: listFastScrollDebounce
                            interval: 75
                            repeat: false
                            onTriggered: listViewportProbeTimer.restart()
                        }

                        Timer {
                            id: listViewportProbeTimer
                            interval: 35
                            repeat: false
                            onTriggered: fileListView.probeVisibleListRange()
                        }

                        // Smart Viewport Watchdog: Periodically verifies no visible item in sight was missed
                        Timer {
                            id: listPreviewWatchdog
                            interval: 450
                            repeat: true
                            running: fileListView.visible && fileListView.count > 0
                            onTriggered: fileListView.probeVisibleListRange()
                        }

                        readonly property int uniformRowHeight: {
                            if (!backend) return Math.round(38 * Theme.scaleFactor)
                            if (backend.isStorageAnalyzerView) return Math.round(48 * Theme.scaleFactor)
                            if (backend.isMovieFolderView) return Math.round(118 * Theme.scaleFactor)
                            if (backend.isMangaLibraryView) return Math.round(88 * Theme.scaleFactor)
                            if (backend.isMediaLibraryView) return Math.round(74 * Theme.scaleFactor)
                            return Math.round(38 * Theme.scaleFactor)
                        }

                        SmoothScroll {
                            id: listSmoothScroller
                            target: fileListView
                            orientation: Qt.Vertical
                            enableCtrlZoom: true
                        }

                        ScrollBar.vertical: ScrollBar {
                            id: fileListScrollBar
                            anchors.top: parent.top
                            anchors.bottom: parent.bottom
                            anchors.right: parent.right
                            width: Math.round((hovered || pressed ? 13 : 9) * Theme.scaleFactor)
                            active: true
                            policy: ScrollBar.AsNeeded
                            minimumSize: 0.06
                            z: 120
                            onPressedChanged: if (pressed) listSmoothScroller.stopScroll()

                            contentItem: Rectangle {
                                implicitWidth: parent.width
                                radius: width / 2
                                color: fileListScrollBar.pressed ? Theme.accent : (fileListScrollBar.hovered ? Theme.accentHover : "#66a1a1aa")
                            }
                        }

                        delegate: Item {
                            id: rowContainer
                            width: fileListView.width - Math.round(12 * Theme.scaleFactor)
                            readonly property bool isSeriesFolderWithPoster: (backend ? (backend.isMediaLibraryView && !backend.isMovieFolderView && backend.showSeriesPosters) : false) && model.is_dir
                            readonly property bool isMovieRow: (backend ? backend.isMovieFolderView : false) && model.is_movie_item
                            readonly property bool isMangaRow: Boolean(model.is_manga_item) || (backend ? backend.isMangaLibraryView : false)
                            readonly property bool isAnalyzerRow: backend ? backend.isStorageAnalyzerView : false
                            readonly property bool isMediaVideoRow: (backend ? backend.isMediaLibraryView : false) && (!model.is_dir && (model.type === "Video" || isMangaRow) || isSeriesFolderWithPoster || isMovieRow)
                            readonly property bool showMovieSeparator: isMovieRow
                            height: fileListView.uniformRowHeight

                            readonly property string itemPath: model.path
                            readonly property bool itemIsDir: model.is_dir
                            readonly property bool isHiddenEntry: model.name !== undefined && model.name.startsWith(".")
                            opacity: isHiddenEntry ? 0.52 : 1.0

                            function triggerRowPreview() {
                                if (!backend || !model.path) return
                                if (model.is_dir) {
                                    if (!model.folder_previews || model.folder_previews.length === 0) {
                                        backend.requestFolderPreview(model.path)
                                    }
                                } else if (!model.thumb || model.thumb === "") {
                                    backend.requestItemThumbnail(model.path)
                                }
                            }

                            Component.onCompleted: triggerRowPreview()
                            onItemPathChanged: triggerRowPreview()

                            Rectangle {
                                visible: rowContainer.showMovieSeparator && index > 0
                                anchors.top: parent.top
                                anchors.left: parent.left
                                anchors.right: parent.right
                                anchors.leftMargin: 18
                                anchors.rightMargin: 18
                                height: 1
                                color: "#38ffffff"
                            }

                            Rectangle {
                                id: rowDelegate
                                anchors.fill: parent
                                anchors.leftMargin: 6
                                anchors.rightMargin: 6
                                anchors.topMargin: rowContainer.showMovieSeparator ? 9 : 1
                                anchors.bottomMargin: rowContainer.showMovieSeparator ? 9 : 1
                                radius: Theme.radiusMedium

                                readonly property bool isSelected: Boolean(model.is_selected)
                                readonly property bool isDropHovered: model.is_dir && root.hoveredSubfolderPath === model.path
                                color: isDropHovered ? "#350078d4" : (isSelected ? Theme.bgSelected : (itemArea.containsMouse ? Theme.bgHover : "transparent"))
                                border.color: isDropHovered || isSelected ? Theme.accent : "transparent"
                                border.width: isDropHovered ? 2 : (isSelected ? 1 : 0)

                                RowLayout {
                                    anchors.fill: parent
                                    anchors.leftMargin: 12
                                    anchors.rightMargin: 12
                                    spacing: 12

                                    Item {
                                        readonly property bool hasVerticalPoster: (rowContainer.isMovieRow || rowContainer.isSeriesFolderWithPoster || (rowContainer.isMangaRow && model.is_dir)) && model.poster !== undefined && model.poster !== ""
                                        readonly property bool isPortraitThumb: hasVerticalPoster || (rowContainer.isMangaRow && !model.is_dir)
                                        implicitWidth: Math.round((isPortraitThumb ? (rowContainer.isMovieRow ? 70 : 54) : (rowContainer.isMovieRow ? 110 : (rowContainer.isMediaVideoRow ? 92 : 24))) * Theme.scaleFactor)
                                        implicitHeight: Math.round((isPortraitThumb ? (rowContainer.isMovieRow ? 102 : 76) : (rowContainer.isMovieRow ? 76 : (rowContainer.isMediaVideoRow ? 54 : 24))) * Theme.scaleFactor)

                                        FolderPreviewIcon {
                                            anchors.fill: parent
                                            visible: model.is_dir && !parent.hasVerticalPoster
                                            previews: model.folder_previews
                                        }

                                        Item {
                                            id: listThumbFrame
                                            anchors.fill: parent
                                            visible: parent.hasVerticalPoster || (!model.is_dir && (model.thumb !== "" || (model.icon && (model.icon.indexOf("/") !== -1 || model.icon.indexOf(".") !== -1))))

                                            Image {
                                                anchors.fill: parent
                                                readonly property bool isVectorSvg: !parent.parent.hasVerticalPoster && model.thumb === "" && model.icon !== undefined && model.icon.toLowerCase().endsWith(".svg")
                                                source: parent.visible
                                                        ? (parent.parent.hasVerticalPoster
                                                           ? ("file://" + model.poster)
                                                           : (model.thumb !== "" ? ("file://" + model.thumb) : ("file://" + model.icon)))
                                                        : ""
                                                fillMode: parent.parent.hasVerticalPoster ? Image.PreserveAspectFit : (rowContainer.isMediaVideoRow ? Image.PreserveAspectCrop : Image.PreserveAspectFit)
                                                sourceSize.width: isVectorSvg ? Math.round(width * Screen.devicePixelRatio * 2.0) : 0
                                                sourceSize.height: isVectorSvg ? Math.round(height * Screen.devicePixelRatio * 2.0) : 0
                                                opacity: (rowContainer.isMediaVideoRow && !model.is_dir && Boolean(model.is_watched)) ? 0.45 : 1.0
                                                asynchronous: !isVectorSvg
                                                cache: true
                                                smooth: true
                                                mipmap: true
                                            }

                                            // Small corner checkmark on List View read manga/video thumbnail (dimming applied directly to Image alpha)
                                            Rectangle {
                                                visible: rowContainer.isMediaVideoRow && !model.is_dir && Boolean(model.is_watched)
                                                anchors.right: parent.right
                                                anchors.top: parent.top
                                                anchors.margins: 3
                                                width: Math.round(16 * Theme.scaleFactor)
                                                height: Math.round(16 * Theme.scaleFactor)
                                                radius: width / 2
                                                color: "#10b981"

                                                Text {
                                                    anchors.centerIn: parent
                                                    text: "✓"
                                                    color: "#ffffff"
                                                    font.pixelSize: Math.round(9.5 * Theme.scaleFactor)
                                                    font.bold: true
                                                }
                                            }
                                        }

                                        Rectangle {
                                            anchors.fill: parent
                                            visible: Boolean(model.is_missing_episode)
                                            radius: Theme.radiusSmall
                                            color: "#1b1d28"
                                            border.color: "#3894a3b8"
                                            border.width: 1

                                            Text {
                                                anchors.centerIn: parent
                                                text: "UNWATCHED"
                                                color: "#94a3b8"
                                                font.pixelSize: Math.round(7.5 * Theme.scaleFactor)
                                                font.bold: true
                                                font.letterSpacing: 1.1
                                            }
                                        }

                                        Text {
                                            anchors.centerIn: parent
                                            visible: !model.is_dir && !listThumbFrame.visible && !Boolean(model.is_missing_episode)
                                            text: model.icon
                                            font.pixelSize: Theme.fontSizeIcon
                                        }
                                    }

                                    Rectangle {
                                        visible: rowContainer.isMediaVideoRow && !model.is_movie_item && model.episode_num !== ""
                                        implicitWidth: Math.max(Math.round(32 * Theme.scaleFactor), epNumTxt.implicitWidth + 12)
                                        implicitHeight: Math.round(22 * Theme.scaleFactor)
                                        radius: Theme.radiusSmall
                                        color: model.is_watched ? "#1f10b981" : Qt.rgba(Theme.accent.r, Theme.accent.g, Theme.accent.b, 0.15)
                                        border.color: model.is_watched ? "#4010b981" : Qt.rgba(Theme.accent.r, Theme.accent.g, Theme.accent.b, 0.35)
                                        border.width: 1
                                        Layout.alignment: Qt.AlignVCenter

                                        Text {
                                            id: epNumTxt
                                            anchors.centerIn: parent
                                            text: model.episode_num
                                            color: model.is_watched ? "#34d399" : Theme.accent
                                            font.pixelSize: Theme.fontSizeSmall
                                            font.bold: true
                                        }
                                    }

                                    ColumnLayout {
                                        Layout.fillWidth: true
                                        Layout.alignment: Qt.AlignVCenter
                                        spacing: rowContainer.isMediaVideoRow ? 5 : 0

                                        RowLayout {
                                            Layout.fillWidth: true
                                            spacing: 8

                                            ColumnLayout {
                                                Layout.fillWidth: true
                                                spacing: rowContainer.isMovieRow ? 3 : 1

                                                RowLayout {
                                                    Layout.fillWidth: true
                                                    spacing: 8

                                                    Text {
                                                        visible: Boolean(model.is_pinned)
                                                        text: "📌"
                                                        font.pixelSize: Theme.fontSizeSmall
                                                    }

                                                    Text {
                                                        Layout.fillWidth: true
                                                        text: (rowContainer.isMediaVideoRow && model.episode_title && model.episode_title !== "")
                                                              ? model.episode_title
                                                              : model.name
                                                        color: (rowContainer.isMediaVideoRow && model.is_watched) ? Theme.textSecondary : Theme.textPrimary
                                                        font.pixelSize: rowContainer.isMovieRow ? Theme.fontSizeMedium : Theme.fontSizeNormal
                                                        font.bold: rowDelegate.isSelected || rowContainer.isMediaVideoRow
                                                        horizontalAlignment: Text.AlignLeft
                                                        elide: Text.ElideRight
                                                    }

                                                    Rectangle {
                                                        visible: rowContainer.isMediaVideoRow && model.rating !== undefined && model.rating !== ""
                                                        implicitWidth: ratingBadgeTxt.implicitWidth + 10
                                                        implicitHeight: Math.round(17 * Theme.scaleFactor)
                                                        radius: Theme.radiusSmall
                                                        color: "#22fbbf24"
                                                        border.color: "#66fbbf24"
                                                        border.width: 1

                                                        Text {
                                                            id: ratingBadgeTxt
                                                            anchors.centerIn: parent
                                                            text: "⭐ " + model.rating
                                                            color: "#fbbf24"
                                                            font.pixelSize: Math.round(8.5 * Theme.scaleFactor)
                                                            font.bold: true
                                                        }
                                                    }
                                                }

                                                Text {
                                                    visible: rowContainer.isMediaVideoRow && model.episode_title !== undefined && model.episode_title !== "" && model.episode_title !== model.name
                                                    Layout.fillWidth: true
                                                    text: model.name
                                                    color: Theme.textTertiary
                                                    font.pixelSize: Math.round(9.5 * Theme.scaleFactor)
                                                    horizontalAlignment: Text.AlignLeft
                                                    elide: Text.ElideMiddle
                                                }

                                                Text {
                                                    visible: rowContainer.isMovieRow && model.overview !== undefined && model.overview !== ""
                                                    Layout.fillWidth: true
                                                    text: model.overview || ""
                                                    color: Theme.textSecondary
                                                    font.pixelSize: Theme.fontSizeSmall
                                                    horizontalAlignment: Text.AlignLeft
                                                    maximumLineCount: 2
                                                    wrapMode: Text.WordWrap
                                                    elide: Text.ElideRight
                                                }
                                            }

                                            Rectangle {
                                                visible: rowContainer.isMediaVideoRow && model.is_new && !model.is_watched
                                                implicitWidth: newLabel.implicitWidth + 10
                                                implicitHeight: Math.round(17 * Theme.scaleFactor)
                                                radius: Theme.radiusSmall
                                                color: "#22f59e0b"
                                                border.color: "#f59e0b"
                                                border.width: 1

                                                Text {
                                                    id: newLabel
                                                    anchors.centerIn: parent
                                                    text: "NEW"
                                                    color: "#fbbf24"
                                                    font.pixelSize: Math.round(8.5 * Theme.scaleFactor)
                                                    font.bold: true
                                                }
                                            }

                                            Rectangle {
                                                visible: rowContainer.isMediaVideoRow && model.is_hdr
                                                implicitWidth: hdrLabel.implicitWidth + Math.round(10 * Theme.scaleFactor)
                                                implicitHeight: Math.round(16 * Theme.scaleFactor)
                                                radius: Math.round(3 * Theme.scaleFactor)
                                                gradient: Gradient {
                                                    GradientStop { position: 0.0; color: "#28e2e8f0" }
                                                    GradientStop { position: 1.0; color: "#1294a3b8" }
                                                }
                                                border.color: "#e2e8f0"
                                                border.width: 1

                                                Text {
                                                    id: hdrLabel
                                                    anchors.centerIn: parent
                                                    text: "HDR"
                                                    color: "#f1f5f9"
                                                    font.pixelSize: Math.round(8 * Theme.scaleFactor)
                                                    font.bold: true
                                                    font.letterSpacing: 0.8
                                                }
                                            }

                                            Rectangle {
                                                visible: rowContainer.isMediaVideoRow && model.is_watched
                                                width: Math.round(18 * Theme.scaleFactor)
                                                height: Math.round(18 * Theme.scaleFactor)
                                                radius: width / 2
                                                color: "#10b981"
                                                border.color: "#34d399"
                                                border.width: 1

                                                Text {
                                                    anchors.centerIn: parent
                                                    text: "✓"
                                                    color: "#ffffff"
                                                    font.pixelSize: Math.round(11 * Theme.scaleFactor)
                                                    font.bold: true
                                                }
                                            }
                                        }

                                        Rectangle {
                                            visible: rowContainer.isMediaVideoRow && !model.is_dir
                                            Layout.fillWidth: true
                                            height: Math.max(3, Math.round(3.5 * Theme.scaleFactor))
                                            radius: height / 2
                                            color: "#28ffffff"
                                            clip: true

                                            Rectangle {
                                                width: parent.width * Math.min(1.0, Math.max(0.0, model.progress))
                                                height: parent.height
                                                radius: parent.radius
                                                color: model.is_watched ? "#10b981" : Theme.accent
                                            }
                                        }

                                        RowLayout {
                                            visible: rowContainer.isAnalyzerRow
                                            Layout.fillWidth: true
                                            spacing: 8

                                            Rectangle {
                                                Layout.fillWidth: true
                                                height: Math.round(5 * Theme.scaleFactor)
                                                radius: height / 2
                                                color: "#22ffffff"
                                                clip: true

                                                Rectangle {
                                                    width: parent.width * Math.min(1.0, Math.max(0.015, model.size_ratio !== undefined ? model.size_ratio : 0.0))
                                                    height: parent.height
                                                    radius: parent.radius
                                                    color: (model.size_ratio !== undefined && model.size_ratio > 0.50)
                                                           ? "#f87171"
                                                           : ((model.size_ratio !== undefined && model.size_ratio > 0.20) ? "#f59e0b" : "#38bdf8")
                                                }
                                            }

                                            Text {
                                                text: model.percent_str !== undefined ? model.percent_str : ""
                                                color: Theme.textSecondary
                                                font.pixelSize: Math.round(9 * Theme.scaleFactor)
                                                font.bold: true
                                                Layout.preferredWidth: Math.round(42 * Theme.scaleFactor)
                                                horizontalAlignment: Text.AlignRight
                                            }
                                        }
                                    }

                                    Text {
                                        visible: root.showModifiedCol
                                        Layout.preferredWidth: Math.round(135 * Theme.scaleFactor)
                                        text: model.modified
                                        color: Theme.textSecondary
                                        font.pixelSize: Theme.fontSizeSmall
                                        elide: Text.ElideRight
                                    }

                                    Text {
                                        visible: root.showSizeCol
                                        Layout.preferredWidth: Math.round(80 * Theme.scaleFactor)
                                        text: model.size
                                        horizontalAlignment: Text.AlignRight
                                        color: Theme.textSecondary
                                        font.pixelSize: Theme.fontSizeSmall
                                        elide: Text.ElideRight
                                    }
                                }

                                MouseArea {
                                    id: itemArea
                                    anchors.fill: parent
                                    hoverEnabled: true
                                    preventStealing: true
                                    acceptedButtons: Qt.LeftButton | Qt.RightButton | Qt.MiddleButton

                                    property point pressPos: Qt.point(0, 0)
                                    property bool isHoldingDrag: false
                                    property bool isReorderingFav: false

                                    onPressed: function(mouse) {
                                        fileListView.forceActiveFocus()
                                        pressPos = Qt.point(mouse.x, mouse.y)
                                        isHoldingDrag = false
                                        isReorderingFav = false

                                        if (!backend) return
                                        var swapped = backend.swapMouseButtons
                                        var isPrimary = swapped ? (mouse.button === Qt.RightButton) : (mouse.button === Qt.LeftButton)

                                        if (isPrimary && mouse.modifiers === Qt.NoModifier && !rowDelegate.isSelected) {
                                            backend.selectItem(model.path, model.name, model.is_dir, model.size, model.modified, model.type, 0)
                                        }
                                    }

                                    onPositionChanged: function(mouse) {
                                        if (!backend) return
                                        var gPos = itemArea.mapToGlobal(mouse.x, mouse.y)
                                        var dx = mouse.x - pressPos.x
                                        var dy = mouse.y - pressPos.y

                                        var swapped = backend.swapMouseButtons
                                        var primaryBtn = swapped ? Qt.RightButton : Qt.LeftButton

                                        if ((mouse.buttons & primaryBtn) && backend.currentPath === "favorites://") {
                                            if (!isReorderingFav && Math.abs(dy) > 8) {
                                                isReorderingFav = true
                                            }
                                            if (isReorderingFav) {
                                                var listPt = fileListView.mapFromGlobal(gPos.x, gPos.y)
                                                var targetIdx = fileListView.indexAt(listPt.x + fileListView.contentX, listPt.y + fileListView.contentY)
                                                if (targetIdx >= 0 && targetIdx !== index) {
                                                    backend.moveFavoriteItem(index, targetIdx)
                                                }
                                            }
                                        } else if (mouse.buttons & primaryBtn) {
                                            if (!isHoldingDrag && (Math.abs(dx) > 12 || Math.abs(dy) > 12)) {
                                                isHoldingDrag = true
                                                if (!rowDelegate.isSelected) {
                                                    backend.selectItem(model.path, model.name, model.is_dir, model.size, model.modified, model.type, mouse.modifiers)
                                                }
                                                backend.startSystemDrag(model.path, model.name, model.icon)
                                                isHoldingDrag = false
                                            }
                                        }
                                    }

                                    onReleased: function(mouse) {
                                        if (!backend) return
                                        if (mouse.button === Qt.MiddleButton && model.is_dir) {
                                            backend.addTab(model.path)
                                            return
                                        }

                                        var swapped = backend.swapMouseButtons
                                        var isPrimary = swapped ? (mouse.button === Qt.RightButton) : (mouse.button === Qt.LeftButton)
                                        var isSecondary = swapped ? (mouse.button === Qt.LeftButton) : (mouse.button === Qt.RightButton)

                                        if (isPrimary) {
                                            if (!isReorderingFav && (mouse.modifiers !== Qt.NoModifier || backend.selectedPaths.length > 1 || !rowDelegate.isSelected)) {
                                                backend.selectItem(model.path, model.name, model.is_dir, model.size, model.modified, model.type, mouse.modifiers)
                                            }
                                            isReorderingFav = false
                                        } else if (isSecondary) {
                                            if (!isHoldingDrag) {
                                                if (!rowDelegate.isSelected) {
                                                    backend.selectItem(model.path, model.name, model.is_dir, model.size, model.modified, model.type, 0)
                                                }
                                                dolphinMenu.targetPath = model.path
                                                dolphinMenu.targetName = model.name
                                                dolphinMenu.showPath = ""
                                                dolphinMenu.isDir = model.is_dir
                                                dolphinMenu.isSearchResult = false
                                                dolphinMenu.isAiringItem = false
                                                dolphinMenu.airingId = ""
                                                dolphinMenu.airingLinkedPath = ""
                                                dolphinMenu.popupSafe(itemArea, mouse.x, mouse.y)
                                            }
                                            isHoldingDrag = false
                                        }
                                    }

                                    onCanceled: {
                                        isReorderingFav = false
                                        isHoldingDrag = false
                                    }

                                    onDoubleClicked: function(mouse) {
                                        if (!backend) return
                                        var swapped = backend.swapMouseButtons
                                        var isPrimary = swapped ? (mouse.button === Qt.RightButton) : (mouse.button === Qt.LeftButton)
                                        if (isPrimary) {
                                            backend.openEntry(model.path)
                                        }
                                    }
                                }
                            }
                        }
                    }

                    GridView {
                        id: fileGridView
                        anchors.fill: parent
                        visible: backend ? (backend.viewMode === "grid" && !backend.isMediaHubView) : false
                        model: visible && backend ? backend.files : null
                        clip: true
                        interactive: false
                        currentIndex: -1
                        highlightFollowsCurrentItem: false
                        keyNavigationWraps: false
                        flickableDirection: Flickable.VerticalFlick
                        boundsBehavior: Flickable.StopAtBounds
                        pixelAligned: true
                        reuseItems: false
                        cacheBuffer: 720
                        focus: true

                        function probeVisibleGridRange() {
                            if (!backend || !fileGridView.visible || fileGridView.count <= 0 || fileGridView.height <= 0) return
                            var gH = fileGridView.height
                            var startY = Math.max(0, fileGridView.contentY)
                            var ch = Math.max(1, fileGridView.cellHeight)
                            var cols = Math.max(1, fileGridView.actualCols)

                            var rScrStart = Math.max(0, Math.floor(startY / ch))
                            var rScrEnd = Math.floor((startY + gH) / ch) + 1
                            var firstScrIdx = Math.max(0, rScrStart * cols)
                            var lastScrIdx = Math.min(fileGridView.count - 1, rScrEnd * cols - 1)

                            var windowStartY = Math.max(0, startY - gH)
                            var windowEndY = startY + gH * 2
                            var rWinStart = Math.max(0, Math.floor(windowStartY / ch))
                            var rWinEnd = Math.floor(windowEndY / ch) + 1
                            var firstWinIdx = Math.max(0, rWinStart * cols)
                            var lastWinIdx = Math.min(fileGridView.count - 1, rWinEnd * cols - 1)

                            backend.ensureVisibleRangePreviews(firstScrIdx, lastScrIdx, firstWinIdx, lastWinIdx)
                        }

                        onCountChanged: {
                            if (backend && (!backend.selectedPaths || backend.selectedPaths.length === 0)) {
                                fileGridView.currentIndex = -1
                            }
                            gridViewportProbeTimer.restart()
                        }
                        onVisibleChanged: if (visible) gridViewportProbeTimer.restart()
                        onHeightChanged: if (visible) gridViewportProbeTimer.restart()
                        onWidthChanged: if (visible) gridViewportProbeTimer.restart()
                        onContentYChanged: {
                            root.saveScrollForCurrentDir()
                            if (!fileGridView.moving) {
                                gridViewportProbeTimer.restart()
                            } else {
                                gridFastScrollDebounce.restart()
                            }
                        }

                        Timer {
                            id: gridFastScrollDebounce
                            interval: 75
                            repeat: false
                            onTriggered: gridViewportProbeTimer.restart()
                        }

                        Timer {
                            id: gridViewportProbeTimer
                            interval: 35
                            repeat: false
                            onTriggered: fileGridView.probeVisibleGridRange()
                        }

                        // Smart Viewport Watchdog for Grid Mode
                        Timer {
                            id: gridPreviewWatchdog
                            interval: 450
                            repeat: true
                            running: fileGridView.visible && fileGridView.count > 0
                            onTriggered: fileGridView.probeVisibleGridRange()
                        }

                        readonly property bool isMoviePosterGrid: backend ? (backend.isMovieFolderView || backend.isMangaLibraryView || (backend.isMediaLibraryView && backend.showSeriesPosters)) : false
                        readonly property int availGridWidth: Math.max(100, fileGridView.width - Math.round(14 * Theme.scaleFactor))
                        readonly property int minCardSize: Math.round((isMoviePosterGrid ? 165 : 145) * Theme.scaleFactor)
                        readonly property int targetCols: (backend && backend.gridColumns > 0) ? backend.gridColumns : Math.max(1, Math.floor(availGridWidth / minCardSize))
                        cellWidth: Math.max(Math.round(115 * Theme.scaleFactor), Math.floor(availGridWidth / Math.max(1, targetCols)))
                        cellHeight: Math.round(cellWidth * (isMoviePosterGrid ? 1.44 : 1.02))
                        readonly property int actualCols: Math.max(1, Math.floor(availGridWidth / Math.max(1, cellWidth)))

                        SmoothScroll {
                            id: gridSmoothScroller
                            target: fileGridView
                            orientation: Qt.Vertical
                            enableCtrlZoom: true
                        }

                        ScrollBar.vertical: ScrollBar {
                            id: fileGridScrollBar
                            anchors.top: parent.top
                            anchors.bottom: parent.bottom
                            anchors.right: parent.right
                            width: Math.round((hovered || pressed ? 13 : 9) * Theme.scaleFactor)
                            active: true
                            policy: ScrollBar.AsNeeded
                            minimumSize: 0.06
                            z: 120
                            onPressedChanged: if (pressed) gridSmoothScroller.stopScroll()

                            contentItem: Rectangle {
                                implicitWidth: parent.width
                                radius: width / 2
                                color: fileGridScrollBar.pressed ? Theme.accent : (fileGridScrollBar.hovered ? Theme.accentHover : "#66a1a1aa")
                            }
                        }

                        delegate: Item {
                            id: gridContainer
                            width: fileGridView.cellWidth
                            height: fileGridView.cellHeight

                            readonly property string itemPath: model.path
                            readonly property bool itemIsDir: model.is_dir
                            readonly property bool isHiddenEntry: model.name !== undefined && model.name.startsWith(".")
                            opacity: isHiddenEntry ? 0.52 : 1.0
                            readonly property bool isSelected: Boolean(model.is_selected)
                            readonly property bool isFloatingStyle: backend ? (backend.gridStyle === "floating") : true
                            readonly property bool hasMoviePoster: model.poster !== undefined && model.poster !== "" && (!model.is_dir || (backend && backend.showSeriesPosters))
                            readonly property bool hasMediaThumb: hasMoviePoster || (!model.is_dir && (model.thumb !== "" || (model.icon && (model.icon.indexOf("/") !== -1 || model.icon.indexOf(".") !== -1))))

                            function triggerGridPreview() {
                                if (!backend || !model.path) return
                                if (model.is_dir) {
                                    if (!model.folder_previews || model.folder_previews.length === 0) {
                                        backend.requestFolderPreview(model.path)
                                    }
                                } else if (!model.thumb || model.thumb === "") {
                                    backend.requestItemThumbnail(model.path)
                                }
                            }

                            Component.onCompleted: triggerGridPreview()
                            onItemPathChanged: triggerGridPreview()

                            Rectangle {
                                id: gridDelegate
                                width: fileGridView.cellWidth - 10
                                height: fileGridView.cellHeight - 10
                                anchors.centerIn: parent
                                radius: Theme.radiusLarge

                                readonly property bool isDropHovered: model.is_dir && root.hoveredSubfolderPath === model.path

                                color: isDropHovered
                                       ? "#380078d4"
                                       : (gridContainer.isFloatingStyle
                                          ? (gridContainer.isSelected ? "#280078d4" : (gridMouseArea.containsMouse ? "#1affffff" : "transparent"))
                                          : (gridContainer.isSelected ? Theme.bgSelected : (gridMouseArea.containsMouse ? Theme.bgHover : Theme.bgCard)))
                                border.color: isDropHovered || gridContainer.isSelected
                                              ? Theme.accent
                                              : (gridContainer.isFloatingStyle ? (gridMouseArea.containsMouse ? "#35ffffff" : "transparent") : Theme.borderDim)
                                border.width: isDropHovered || gridContainer.isSelected ? 2 : 1

                                ColumnLayout {
                                    anchors.fill: parent
                                    anchors.margins: gridContainer.isFloatingStyle ? 6 : 8
                                    spacing: 6

                                    Item {
                                        id: previewSlot
                                        Layout.fillWidth: true
                                        Layout.fillHeight: true

                                        Rectangle {
                                            visible: Boolean(model.is_pinned)
                                            anchors.left: parent.left
                                            anchors.top: parent.top
                                            anchors.margins: 4
                                            z: 30
                                            width: Math.round(20 * Theme.scaleFactor)
                                            height: Math.round(20 * Theme.scaleFactor)
                                            radius: width / 2
                                            color: "#cc18181f"
                                            border.color: Theme.accent
                                            border.width: 1
                                            Text {
                                                anchors.centerIn: parent
                                                text: "📌"
                                                font.pixelSize: Math.round(9 * Theme.scaleFactor)
                                            }
                                        }

                                        FolderPreviewIcon {
                                            visible: model.is_dir && !gridContainer.hasMoviePoster
                                            width: Math.min(parent.width * 0.88, parent.height * 0.96)
                                            height: width * 0.88
                                            anchors.centerIn: parent
                                            previews: model.folder_previews
                                            isSelected: gridContainer.isSelected
                                        }

                                        Item {
                                            readonly property bool isGridMangaOrVideo: !model.is_dir && (model.type === "Video" || Boolean(model.is_manga_item) || (backend && backend.isMangaLibraryView))
                                            readonly property bool isGridDone: isGridMangaOrVideo && Boolean(model.is_watched)
                                            readonly property real isGridProg: isGridMangaOrVideo ? Number(model.progress || 0) : 0
                                            visible: gridContainer.hasMoviePoster || (!model.is_dir && gridContainer.hasMediaThumb)
                                            anchors.fill: parent

                                            Image {
                                                id: thumbImg
                                                anchors.centerIn: parent
                                                readonly property bool isVectorSvg: !gridContainer.hasMoviePoster && model.thumb === "" && model.icon !== undefined && model.icon.toLowerCase().endsWith(".svg")
                                                width: isVectorSvg ? Math.min(parent.width * 0.64, parent.height * 0.72) : parent.width
                                                height: isVectorSvg ? width : parent.height
                                                source: parent.visible
                                                        ? (gridContainer.hasMoviePoster
                                                           ? ("file://" + model.poster)
                                                           : (model.thumb !== "" ? ("file://" + model.thumb) : ("file://" + model.icon)))
                                                        : ""
                                                fillMode: Image.PreserveAspectFit
                                                sourceSize.width: isVectorSvg ? Math.round(width * Screen.devicePixelRatio * 2.0) : 0
                                                sourceSize.height: isVectorSvg ? Math.round(height * Screen.devicePixelRatio * 2.0) : 0
                                                opacity: parent.isGridDone ? 0.42 : 1.0
                                                asynchronous: !isVectorSvg
                                                cache: true
                                                smooth: true
                                                mipmap: true
                                            }

                                            Rectangle {
                                                readonly property bool isGridMangaOrVideo: parent.isGridMangaOrVideo
                                                readonly property bool isGridDone: parent.isGridDone
                                                readonly property real isGridProg: parent.isGridProg
                                                anchors.centerIn: thumbImg
                                                width: thumbImg.paintedWidth > 0 ? Math.round(thumbImg.paintedWidth) : 0
                                                height: thumbImg.paintedHeight > 0 ? Math.round(thumbImg.paintedHeight) : 0
                                                radius: Math.max(6, Math.min(width, height) * 0.08)
                                                color: "transparent"
                                                border.color: gridContainer.isSelected ? Theme.accent : "transparent"
                                                border.width: gridContainer.isSelected ? 2 : 0
                                                clip: true
                                                visible: thumbImg.status === Image.Ready && width > 0 && height > 0

                                                // Top-right green check circle (dimming is applied directly via thumbImg.opacity for pixel-exact corner match!)
                                                Rectangle {
                                                    visible: parent.isGridDone
                                                    anchors.right: parent.right
                                                    anchors.top: parent.top
                                                    anchors.margins: 6
                                                    width: Math.round(22 * Theme.scaleFactor)
                                                    height: Math.round(22 * Theme.scaleFactor)
                                                    radius: width / 2
                                                    color: "#10b981"

                                                    Text {
                                                        anchors.centerIn: parent
                                                        text: "✓"
                                                        color: "#ffffff"
                                                        font.pixelSize: Math.round(11 * Theme.scaleFactor)
                                                        font.bold: true
                                                    }
                                                }

                                                // Centered READ / WATCHED pill
                                                Rectangle {
                                                    visible: parent.isGridDone
                                                    anchors.centerIn: parent
                                                    implicitWidth: gridDoneTxt.implicitWidth + Math.round(16 * Theme.scaleFactor)
                                                    implicitHeight: Math.round(22 * Theme.scaleFactor)
                                                    radius: Math.round(11 * Theme.scaleFactor)
                                                    color: "#cc071f17"
                                                    border.color: "#10b981"
                                                    border.width: 1

                                                    Text {
                                                        id: gridDoneTxt
                                                        anchors.centerIn: parent
                                                        text: (Boolean(model.is_manga_item) || (backend && backend.isMangaLibraryView)) ? "✓ READ" : "✓ WATCHED"
                                                        color: "#34d399"
                                                        font.pixelSize: Math.round(9 * Theme.scaleFactor)
                                                        font.bold: true
                                                        font.letterSpacing: 0.6
                                                    }
                                                }

                                                // Sleek 4px progress bar along bottom edge for in-progress chapters/episodes
                                                Rectangle {
                                                    visible: parent.isGridMangaOrVideo && !parent.isGridDone && parent.isGridProg > 0.0
                                                    anchors.left: parent.left
                                                    anchors.right: parent.right
                                                    anchors.bottom: parent.bottom
                                                    anchors.margins: 6
                                                    height: Math.max(4, Math.round(4 * Theme.scaleFactor))
                                                    radius: height / 2
                                                    color: "#88000000"
                                                    clip: true

                                                    Rectangle {
                                                        width: Math.max(6, parent.width * Math.min(1.0, Math.max(0.0, parent.parent.isGridProg)))
                                                        height: parent.height
                                                        radius: parent.radius
                                                        color: (Boolean(model.is_manga_item) || (backend && backend.isMangaLibraryView)) ? "#0a84ff" : Theme.accent
                                                    }
                                                }

                                                Rectangle {
                                                    visible: model.type === "Video" && model.is_hdr
                                                    anchors.right: parent.right
                                                    anchors.top: parent.top
                                                    anchors.margins: 5
                                                    implicitWidth: gridHdrTxt.implicitWidth + Math.round(8 * Theme.scaleFactor)
                                                    implicitHeight: Math.round(15 * Theme.scaleFactor)
                                                    radius: Math.round(3 * Theme.scaleFactor)
                                                    color: "#cc1e293b"
                                                    border.color: "#e2e8f0"
                                                    border.width: 1

                                                    Text {
                                                        id: gridHdrTxt
                                                        anchors.centerIn: parent
                                                        text: "HDR"
                                                        color: "#f8fafc"
                                                        font.pixelSize: Math.round(7.5 * Theme.scaleFactor)
                                                        font.bold: true
                                                        font.letterSpacing: 0.7
                                                    }
                                                }

                                                Rectangle {
                                                    visible: model.type === "Video"
                                                    anchors.right: parent.right
                                                    anchors.bottom: parent.bottom
                                                    anchors.margins: 5
                                                    width: Math.round(22 * Theme.scaleFactor)
                                                    height: Math.round(22 * Theme.scaleFactor)
                                                    radius: width / 2
                                                    color: "#cc000000"
                                                    border.color: "#60ffffff"
                                                    border.width: 1

                                                    Text {
                                                        anchors.centerIn: parent
                                                        text: "▶"
                                                        color: "#ffffff"
                                                        font.pixelSize: Math.round(9 * Theme.scaleFactor)
                                                    }
                                                }
                                            }
                                        }

                                        Rectangle {
                                            visible: !model.is_dir && !gridContainer.hasMediaThumb
                                            width: Math.min(parent.width * 0.72, parent.height * 0.82)
                                            height: width * 1.12
                                            anchors.centerIn: parent
                                            radius: Theme.radiusMedium
                                            color: Boolean(model.is_missing_episode) ? "#1b1d28" : Theme.bgSurface
                                            border.color: Boolean(model.is_missing_episode) ? "#4594a3b8" : Theme.borderDim
                                            border.width: 1

                                            Text {
                                                anchors.centerIn: parent
                                                text: Boolean(model.is_missing_episode) ? "UNWATCHED" : model.icon
                                                color: Boolean(model.is_missing_episode) ? "#94a3b8" : Theme.textPrimary
                                                font.bold: Boolean(model.is_missing_episode)
                                                font.pixelSize: Boolean(model.is_missing_episode) ? Math.round(9.5 * Theme.scaleFactor) : Math.round(32 * Theme.scaleFactor)
                                                font.letterSpacing: Boolean(model.is_missing_episode) ? 1.4 : 0
                                            }
                                        }
                                    }

                                    Rectangle {
                                        Layout.fillWidth: true
                                        Layout.preferredHeight: nameLabel.implicitHeight + 6
                                        color: gridContainer.isFloatingStyle && gridContainer.isSelected ? Theme.accent : "transparent"
                                        radius: Theme.radiusSmall

                                        Text {
                                            id: nameLabel
                                            anchors.centerIn: parent
                                            width: parent.width - 8
                                            text: (model.episode_title !== undefined && model.episode_title !== "") ? model.episode_title : model.name
                                            color: Theme.textPrimary
                                            font.pixelSize: Theme.fontSizeSmall
                                            font.bold: gridContainer.isSelected || gridContainer.hasMoviePoster
                                            horizontalAlignment: Text.AlignHCenter
                                            elide: Text.ElideMiddle
                                            maximumLineCount: 2
                                            wrapMode: Text.WrapAnywhere
                                        }
                                    }
                                }

                                MouseArea {
                                    id: gridMouseArea
                                    anchors.fill: parent
                                    hoverEnabled: true
                                    preventStealing: true
                                    acceptedButtons: Qt.LeftButton | Qt.RightButton | Qt.MiddleButton

                                    property point pressPos: Qt.point(0, 0)
                                    property bool isHoldingDrag: false
                                    property bool isReorderingFav: false

                                    onPressed: function(mouse) {
                                        fileGridView.forceActiveFocus()
                                        pressPos = Qt.point(mouse.x, mouse.y)
                                        isHoldingDrag = false
                                        isReorderingFav = false

                                        if (!backend) return
                                        var swapped = backend.swapMouseButtons
                                        var isPrimary = swapped ? (mouse.button === Qt.RightButton) : (mouse.button === Qt.LeftButton)

                                        if (isPrimary && mouse.modifiers === Qt.NoModifier && !gridContainer.isSelected) {
                                            backend.selectItem(model.path, model.name, model.is_dir, model.size, model.modified, model.type, 0)
                                        }
                                    }

                                    onPositionChanged: function(mouse) {
                                        if (!backend) return
                                        var gPos = gridMouseArea.mapToGlobal(mouse.x, mouse.y)
                                        var dx = mouse.x - pressPos.x
                                        var dy = mouse.y - pressPos.y

                                        var swapped = backend.swapMouseButtons
                                        var primaryBtn = swapped ? Qt.RightButton : Qt.LeftButton

                                        if ((mouse.buttons & primaryBtn) && backend.currentPath === "favorites://") {
                                            if (!isReorderingFav && (Math.abs(dx) > 8 || Math.abs(dy) > 8)) {
                                                isReorderingFav = true
                                            }
                                            if (isReorderingFav) {
                                                var gridPt = fileGridView.mapFromGlobal(gPos.x, gPos.y)
                                                var targetGridIdx = fileGridView.indexAt(gridPt.x + fileGridView.contentX, gridPt.y + fileGridView.contentY)
                                                if (targetGridIdx >= 0 && targetGridIdx !== index) {
                                                    backend.moveFavoriteItem(index, targetGridIdx)
                                                }
                                            }
                                        } else if (mouse.buttons & primaryBtn) {
                                            if (!isHoldingDrag && (Math.abs(dx) > 12 || Math.abs(dy) > 12)) {
                                                isHoldingDrag = true
                                                if (!gridContainer.isSelected) {
                                                    backend.selectItem(model.path, model.name, model.is_dir, model.size, model.modified, model.type, mouse.modifiers)
                                                }
                                                backend.startSystemDrag(model.path, model.name, model.icon)
                                                isHoldingDrag = false
                                            }
                                        }
                                    }

                                    onReleased: function(mouse) {
                                        if (!backend) return
                                        if (mouse.button === Qt.MiddleButton && model.is_dir) {
                                            backend.addTab(model.path)
                                            return
                                        }

                                        var swapped = backend.swapMouseButtons
                                        var isPrimary = swapped ? (mouse.button === Qt.RightButton) : (mouse.button === Qt.LeftButton)
                                        var isSecondary = swapped ? (mouse.button === Qt.LeftButton) : (mouse.button === Qt.RightButton)

                                        if (isPrimary) {
                                            if (!isReorderingFav && (mouse.modifiers !== Qt.NoModifier || backend.selectedPaths.length > 1 || !gridContainer.isSelected)) {
                                                backend.selectItem(model.path, model.name, model.is_dir, model.size, model.modified, model.type, mouse.modifiers)
                                            }
                                            isReorderingFav = false
                                        } else if (isSecondary) {
                                            if (!isHoldingDrag) {
                                                if (!gridContainer.isSelected) {
                                                    backend.selectItem(model.path, model.name, model.is_dir, model.size, model.modified, model.type, 0)
                                                }
                                                dolphinMenu.targetPath = model.path
                                                dolphinMenu.targetName = model.name
                                                dolphinMenu.showPath = ""
                                                dolphinMenu.isDir = model.is_dir
                                                dolphinMenu.isSearchResult = false
                                                dolphinMenu.isAiringItem = false
                                                dolphinMenu.airingId = ""
                                                dolphinMenu.airingLinkedPath = ""
                                                dolphinMenu.popupSafe(gridMouseArea, mouse.x, mouse.y)
                                            }
                                            isHoldingDrag = false
                                        }
                                    }

                                    onCanceled: {
                                        isReorderingFav = false
                                        isHoldingDrag = false
                                    }

                                    onDoubleClicked: function(mouse) {
                                        if (!backend) return
                                        var swapped = backend.swapMouseButtons
                                        var isPrimary = swapped ? (mouse.button === Qt.RightButton) : (mouse.button === Qt.LeftButton)
                                        if (isPrimary) {
                                            backend.openEntry(model.path)
                                        }
                                    }
                                }
                            }
                        }
                    }

                    // Viewport-Level Marquee Selection Overlay & Empty-Space Handler (Sibling to ListView/GridView)
                    Rectangle {
                        id: marqueeBoxOverlay
                        visible: false
                        z: 210
                        color: "#280078d4"
                        border.color: Theme.accent
                        border.width: 1
                        radius: 4
                    }

                    MouseArea {
                        id: viewportMarqueeArea
                        anchors.fill: parent
                        anchors.rightMargin: Math.round(18 * Theme.scaleFactor)
                        z: isMarqueeActive ? 200 : 10
                        enabled: (backend ? !backend.isMediaHubView : true) && !fileListScrollBar.pressed && !fileGridScrollBar.pressed
                        preventStealing: true
                        propagateComposedEvents: false
                        acceptedButtons: Qt.LeftButton | Qt.RightButton

                        property real startContentX: 0
                        property real startContentY: 0
                        property bool isMarqueeActive: false
                        property var baseSelectedPaths: []

                        function activeFlick() {
                            return (backend && backend.viewMode === "grid") ? fileGridView : fileListView
                        }

                        function isPointOnInnerCard(av, viewX, viewY, cx, cy) {
                            var hitItem = av.itemAt(cx, cy)
                            if (hitItem === null) return false
                            if (backend && backend.viewMode === "details") {
                                // Allow starting marquee drag from the left/right margins of the list view
                                var marginX = Math.round(14 * Theme.scaleFactor)
                                if (viewX < marginX || viewX > av.width - marginX) {
                                    return false
                                }
                            } else if (backend && backend.viewMode === "grid") {
                                // Allow starting marquee drag in the gaps between grid cards
                                var ptInCell = av.contentItem.mapToItem(hitItem, cx, cy)
                                var pad = Math.round(8 * Theme.scaleFactor)
                                if (ptInCell.x < pad || ptInCell.x > hitItem.width - pad || ptInCell.y < pad || ptInCell.y > hitItem.height - pad) {
                                    return false
                                }
                            }
                            return true
                        }

                        onPressed: function(mouse) {
                            if (!backend || backend.isMediaHubView || fileListScrollBar.pressed || fileGridScrollBar.pressed) {
                                mouse.accepted = false
                                return
                            }
                            var av = activeFlick()
                            av.forceActiveFocus()
                            var cx = mouse.x + av.contentX
                            var cy = mouse.y + av.contentY

                            // If pressed directly inside an item delegate card, let the item's MouseArea handle click/drag
                            if (isPointOnInnerCard(av, mouse.x, mouse.y, cx, cy)) {
                                mouse.accepted = false
                                return
                            }

                            var swapped = backend.swapMouseButtons
                            var isPrimary = swapped ? (mouse.button === Qt.RightButton) : (mouse.button === Qt.LeftButton)
                            if (isPrimary) {
                                startContentX = cx
                                startContentY = cy
                                isMarqueeActive = false
                                if (mouse.modifiers & Qt.ControlModifier) {
                                    baseSelectedPaths = backend.selectedPaths ? backend.selectedPaths.slice() : []
                                } else {
                                    baseSelectedPaths = []
                                    backend.clearSelection()
                                }
                                mouse.accepted = true
                            } else {
                                mouse.accepted = true
                            }
                        }

                        onPositionChanged: function(mouse) {
                            if (!pressed || !backend) return
                            var swapped = backend.swapMouseButtons
                            var primaryBtn = swapped ? Qt.RightButton : Qt.LeftButton
                            if (!(mouse.buttons & primaryBtn)) return

                            var av = activeFlick()
                            if (mouse.y > av.height - 24) {
                                av.contentY = Math.min(Math.max(0, av.contentHeight - av.height), av.contentY + 14)
                            } else if (mouse.y < 24) {
                                av.contentY = Math.max(0, av.contentY - 14)
                            }

                            var curX = mouse.x + av.contentX
                            var curY = mouse.y + av.contentY
                            if (!isMarqueeActive && (Math.abs(curX - startContentX) > 5 || Math.abs(curY - startContentY) > 5)) {
                                isMarqueeActive = true
                                marqueeBoxOverlay.visible = true
                            }

                            if (isMarqueeActive) {
                                var rx = Math.min(startContentX, curX)
                                var ry = Math.min(startContentY, curY)
                                var rw = Math.abs(curX - startContentX)
                                var rh = Math.abs(curY - startContentY)

                                marqueeBoxOverlay.x = rx - av.contentX
                                marqueeBoxOverlay.y = ry - av.contentY
                                marqueeBoxOverlay.width = rw
                                marqueeBoxOverlay.height = rh

                                var total = av.count
                                var indices = []
                                if (total > 0) {
                                    if (backend.viewMode === "grid") {
                                        var cols = Math.max(1, fileGridView.actualCols)
                                        var cw = Math.max(1, fileGridView.cellWidth)
                                        var ch = Math.max(1, fileGridView.cellHeight)
                                        var cStart = Math.max(0, Math.floor(rx / cw))
                                        var cEnd = Math.min(cols - 1, Math.floor((rx + rw) / cw))
                                        var rStart = Math.max(0, Math.floor(ry / ch))
                                        var rEnd = Math.floor((ry + rh) / ch)
                                        for (var r = rStart; r <= rEnd; r++) {
                                            for (var c = cStart; c <= cEnd; c++) {
                                                var gIdx = r * cols + c
                                                if (gIdx >= 0 && gIdx < total) indices.push(gIdx)
                                            }
                                        }
                                    } else {
                                        var rowH = Math.max(1, fileListView.uniformRowHeight)
                                        var firstIdx = Math.max(0, Math.floor(ry / rowH))
                                        var lastIdx = Math.min(total - 1, Math.floor((ry + rh) / rowH))
                                        for (var i = firstIdx; i <= lastIdx; i++) {
                                            indices.push(i)
                                        }
                                    }
                                    backend.setRubberBandSelection(indices, Boolean(mouse.modifiers & Qt.ControlModifier), viewportMarqueeArea.baseSelectedPaths)
                                }
                            }
                        }

                        onReleased: function(mouse) {
                            mouse.accepted = true
                            if (isMarqueeActive) {
                                isMarqueeActive = false
                                marqueeBoxOverlay.visible = false
                                return
                            }
                            if (!backend) return
                            var swapped = backend.swapMouseButtons
                            var isSecondary = swapped ? (mouse.button === Qt.LeftButton) : (mouse.button === Qt.RightButton)
                            if (isSecondary) {
                                backgroundMenu.popup()
                            }
                        }

                        onCanceled: {
                            isMarqueeActive = false
                            marqueeBoxOverlay.visible = false
                        }
                    }

                    Rectangle {
                        anchors.fill: parent
                        visible: backend ? ((backend.currentPath === "recent://" && backend.isLoadingRecent) || (backend.isStorageAnalyzerView && backend.isAnalyzingStorage)) : false
                        color: Theme.bgBase
                        z: 50

                        ColumnLayout {
                            anchors.centerIn: parent
                            spacing: 12

                            Text {
                                Layout.alignment: Qt.AlignHCenter
                                text: "⏳"
                                font.pixelSize: Math.round(34 * Theme.scaleFactor)
                            }
                            Text {
                                Layout.alignment: Qt.AlignHCenter
                                text: (backend && backend.isStorageAnalyzerView) ? "📊 Analyzing Disk Usage..." : "Loading Recently Added Files..."
                                color: Theme.textPrimary
                                font.pixelSize: Theme.fontSizeTitle
                                font.bold: true
                            }
                            Text {
                                Layout.alignment: Qt.AlignHCenter
                                text: (backend && backend.isStorageAnalyzerView)
                                      ? "Calculating recursive folder sizes and sorting largest first"
                                      : "Scanning monitored folders for the latest files"
                                color: Theme.textSecondary
                                font.pixelSize: Theme.fontSizeSmall
                            }
                        }
                    }
                }
            }
        }
    }
}

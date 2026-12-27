import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import ".."

StyledMenu {
    id: root

    property string targetPath: ""
    property string targetName: ""
    property bool isDir: false
    property var availableApps: (backend && targetPath !== "") ? backend.getAvailableApps(targetPath) : []
    property string defaultApp: (backend && targetPath !== "") ? backend.getDefaultApp(targetPath) : "Default App"
    readonly property bool isVideoTarget: (backend && !root.isDir && targetPath !== "") ? backend.isVideoFile(targetPath) : false
    readonly property bool isExecTarget: (backend && !root.isDir && targetPath !== "") ? backend.isExecutableFile(targetPath) : false
    readonly property bool isArchiveTarget: (backend && !root.isDir && targetPath !== "") ? backend.isArchiveFile(targetPath) : false
    readonly property string archiveSubfolderName: (backend && isArchiveTarget) ? backend.getArchiveBaseName(targetPath) : "Archive"
    readonly property string itemBaseName: {
        if (!targetName) return "Archive"
        var dotIdx = targetName.lastIndexOf(".")
        return (!root.isDir && dotIdx > 0) ? targetName.substring(0, dotIdx) : targetName
    }
    readonly property string shortArchiveBaseName: {
        var b = itemBaseName
        if (b.length > 18) {
            return b.substring(0, 15) + "..."
        }
        return b
    }
    readonly property string shortExtractSubfolderName: {
        var s = archiveSubfolderName
        if (s.length > 18) {
            return s.substring(0, 15) + "..."
        }
        return s
    }
    readonly property bool canInstallFontsTarget: (backend && targetPath !== "") ? backend.canInstallFontsFrom(targetPath) : false
    readonly property bool canResumeTargetFolder: (backend && root.isDir && targetPath !== "") ? backend.canResumeFolder(targetPath) : false
    readonly property bool isFavoritedTarget: (backend && targetPath !== "") ? backend.isPathFavorited(targetPath) : false
    readonly property bool isPinnedTarget: (backend && targetPath !== "") ? backend.isItemPinned(targetPath) : false
    readonly property bool isInTrash: backend ? backend.isTrashView : false
    property string showPath: ""
    property bool isSearchResult: false
    property bool isAiringItem: false
    property string airingId: ""
    property string airingLinkedPath: ""

    readonly property bool hasDialogOpen: renameDialog.visible || customArchiveDialog.visible

    signal requestDesktopMaker(string execPath)
    signal requestPermanentDelete(string targetPath)
    signal requestProperties(string targetPath)
    signal requestAiringLinkModal(string airingId, string airingTitle)
    signal requestBatchRename()
    signal requestSyncplayPicker(string workPath, string workTitle)
    signal requestChangeMangaPoster(string workPath)
    readonly property bool isMangaTarget: (backend && targetPath !== "") ? (root.isDir ? backend.isMangaWorkFolder(targetPath) : backend.isMangaFile(targetPath)) : false

    function popupSafe(anchorItem, mouseX, mouseY) {
        if (anchorItem && mouseX !== undefined && mouseY !== undefined) {
            root.popup(anchorItem, mouseX + 3, mouseY + 3)
        } else {
            root.popup()
        }
    }

    function openRenameModal() {
        newNameField.text = root.targetName
        renameDialog.open()
        newNameField.forceActiveFocus()
        var dotIdx = root.targetName.lastIndexOf(".")
        if (!root.isDir && dotIdx > 0) {
            newNameField.select(0, dotIdx)
        } else {
            newNameField.selectAll()
        }
    }

    // 1. Open / Open in New Tab / Open with Default
    StyledMenuItem {
        iconGlyph: root.isDir ? "📂" : "🚀"
        text: root.isDir ? "Open Folder" : "Open with " + root.defaultApp
        font.bold: true
        onTriggered: if (backend) backend.openEntry(root.targetPath)
    }

    StyledMenuItem {
        visible: backend ? (backend.currentPath === "mediahub://" && root.showPath !== "" && root.showPath !== root.targetPath) : false
        iconGlyph: "📺"
        text: "Go to Show Page"
        font.bold: true
        onTriggered: if (backend) backend.navigateTo(root.showPath)
    }

    StyledMenuItem {
        visible: (backend && backend.currentPath === "mediahub://" && !root.isAiringItem) || root.isSearchResult
        iconGlyph: "📂"
        text: "Open Containing Folder"
        font.bold: true
        onTriggered: if (backend) backend.goToParentFolder(root.targetPath)
    }

    StyledMenuItem {
        visible: root.isAiringItem
        iconGlyph: "➕"
        text: "Increment Watched Episode (+1)"
        font.bold: true
        onTriggered: if (backend) backend.adjustAiringEpisode(root.airingId, 1)
    }

    StyledMenuItem {
        visible: root.isAiringItem
        iconGlyph: "➖"
        text: "Decrement Watched Episode (-1)"
        onTriggered: if (backend) backend.adjustAiringEpisode(root.airingId, -1)
    }

    MenuSeparator {
        visible: root.isAiringItem
        contentItem: Rectangle { implicitHeight: 1; color: Theme.borderDim }
    }

    StyledMenuItem {
        visible: root.isAiringItem
        iconGlyph: "🔗"
        text: root.airingLinkedPath !== "" ? "Change Linked Media Hub Work..." : "Link with Media Hub Work..."
        font.bold: true
        onTriggered: root.requestAiringLinkModal(root.airingId, root.targetName)
    }

    StyledMenuItem {
        visible: root.isAiringItem && root.airingLinkedPath !== ""
        iconGlyph: "▶"
        text: "Resume Next Episode from Linked Work"
        font.bold: true
        onTriggered: if (backend) backend.resumeMediaFolder(root.airingLinkedPath)
    }

    StyledMenuItem {
        visible: root.isAiringItem && root.airingLinkedPath !== ""
        iconGlyph: "⛓️‍💥"
        text: "Unlink Media Hub Work"
        onTriggered: if (backend) backend.linkAiringToMediaFolder(root.airingId, "")
    }

    StyledMenuItem {
        visible: root.isAiringItem && root.airingId.startsWith("al_")
        iconGlyph: "🗑️"
        text: "Remove Custom AniList Work"
        isDanger: true
        font.bold: true
        onTriggered: if (backend) backend.removeCustomAiringWork(root.airingId)
    }

    StyledMenuItem {
        visible: root.isAiringItem && !root.airingId.startsWith("al_")
        iconGlyph: "🚫"
        text: "Ignore this from Airing"
        isDanger: true
        font.bold: true
        onTriggered: if (backend) backend.ignoreAiringItem(root.airingId)
    }

    StyledMenuItem {
        visible: backend ? (backend.currentPath === "mediahub://" && !root.isAiringItem) : false
        iconGlyph: "👁️"
        text: "Hide from Media Hub (Until Progress Changes)"
        isDanger: true
        onTriggered: if (backend) backend.hideFromMediaHub(root.targetPath)
    }

    StyledMenuItem {
        iconGlyph: "▶"
        text: {
            if (!root.canResumeTargetFolder || !backend) return "Resume"
            var info = backend.getResumeFolderInfo(root.targetPath)
            if (!info.has_resume) return "Resume"
            return info.time_str !== ""
                   ? ("Resume " + info.ep_num + "  •  " + info.time_str)
                   : ("Resume " + info.ep_num)
        }
        visible: root.canResumeTargetFolder
        font.bold: true
        onTriggered: if (backend) backend.resumeMediaFolder(root.targetPath)
    }

    StyledMenuItem {
        iconGlyph: "➕"
        text: "Open in New Tab"
        visible: root.isDir
        onTriggered: if (backend) backend.addTab(root.targetPath)
    }

    StyledMenuItem {
        iconGlyph: "📊"
        text: "Storage Analyzer (Largest Items)"
        visible: root.isDir
        font.bold: true
        onTriggered: if (backend) backend.openStorageAnalyzer(root.targetPath)
    }

    StyledMenuItem {
        iconGlyph: "📌"
        text: root.isPinnedTarget ? "Unpin from Top" : "Pin to Top"
        font.bold: true
        visible: !root.isInTrash && !root.isAiringItem && backend && backend.currentPath !== "mediahub://" && backend.currentPath !== "favorites://" && backend.currentPath !== "recent://"
        onTriggered: {
            if (backend) backend.togglePinItem(root.targetPath)
        }
    }

    StyledMenuItem {
        iconGlyph: root.isFavoritedTarget ? "★" : "☆"
        text: root.isFavoritedTarget ? "Remove from Favorites" : "Add to Favorites"
        font.bold: true
        onTriggered: {
            if (!backend) return
            if (root.isFavoritedTarget) {
                backend.removeFromFavorites(root.targetPath)
            } else {
                backend.addToFavorites(root.targetPath)
            }
        }
    }

    StyledMenuItem {
        iconGlyph: "▶️"
        text: "Run Executable"
        visible: root.isExecTarget
        font.bold: true
        onTriggered: if (backend) backend.runExecutable(root.targetPath, false)
    }

    StyledMenuItem {
        iconGlyph: "💻"
        text: "Run in Terminal"
        visible: root.isExecTarget
        onTriggered: if (backend) backend.runExecutable(root.targetPath, true)
    }

    StyledMenuItem {
        iconGlyph: "🚀"
        text: "Add to Applications (.desktop)..."
        visible: root.isExecTarget
        font.bold: true
        onTriggered: root.requestDesktopMaker(root.targetPath)
    }

    StyledMenuItem {
        iconGlyph: "🔤"
        text: "Install / Download Font(s) to System"
        visible: root.canInstallFontsTarget
        font.bold: true
        onTriggered: if (backend) backend.prepareFontInstall(root.targetPath, "")
    }

    StyledMenuItem {
        iconGlyph: "🔆"
        text: "Open MPV with HDR"
        visible: root.isVideoTarget
        font.bold: true
        onTriggered: if (backend) backend.openInMpvCustom(root.targetPath, true)
    }

    StyledMenuItem {
        iconGlyph: "🔄"
        text: "Play in Syncplay"
        visible: root.isVideoTarget
        font.bold: true
        onTriggered: if (backend) backend.launchInSyncplay(root.targetPath, -1)
    }

    StyledMenuItem {
        iconGlyph: "🔄"
        text: "Watch in Syncplay (Choose Episode)..."
        visible: root.isDir && !root.isMangaTarget && (root.canResumeTargetFolder || (backend && backend.isMediaLibraryView))
        font.bold: true
        onTriggered: root.requestSyncplayPicker(root.targetPath, root.targetName)
    }

    StyledMenuItem {
        iconGlyph: "📖"
        text: "Open in AetherView"
        visible: root.isMangaTarget
        font.bold: true
        onTriggered: if (backend) backend.openInAetherView(root.targetPath)
    }

    StyledMenuItem {
        iconGlyph: "🖼️"
        text: "Change Manga Poster..."
        visible: root.isDir && root.isMangaTarget
        font.bold: true
        onTriggered: root.requestChangeMangaPoster(root.targetPath)
    }

    // 2. Open With Submenu
    StyledMenu {
        title: "Open With"
        iconGlyph: "⚡"
        visible: !root.isDir

        Repeater {
            model: root.availableApps
            delegate: StyledMenuItem {
                iconGlyph: "🔹"
                text: modelData.name
                onTriggered: backend.openWithApp(root.targetPath, modelData.cmd)
            }
        }

        MenuSeparator {
            visible: root.availableApps.length > 0
            contentItem: Rectangle { implicitHeight: 1; color: Theme.borderDim }
        }

        StyledMenuItem {
            iconGlyph: "⚙️"
            text: "System Default..."
            onTriggered: backend.openEntry(root.targetPath)
        }
    }

    MenuSeparator {
        contentItem: Rectangle { implicitHeight: 1; color: Theme.borderDim }
    }

    // 3. Cut, Copy, Paste, Copy Location, Duplicate, Rename
    StyledMenuItem {
        iconGlyph: "✂️"
        text: "Cut"
        shortcutText: "Ctrl+X"
        onTriggered: if (backend) backend.stageClipboard(root.targetPath, true)
    }

    StyledMenuItem {
        iconGlyph: "📋"
        text: "Copy"
        shortcutText: "Ctrl+C"
        onTriggered: if (backend) backend.stageClipboard(root.targetPath, false)
    }

    StyledMenuItem {
        iconGlyph: "📥"
        text: root.isDir ? "Paste Into Folder" : "Paste Here"
        shortcutText: "Ctrl+V"
        enabled: backend ? (backend.hasClipboardItems || backend.getClipboardPath() !== "") : false
        onTriggered: {
            if (!backend) return
            var dest = root.isDir ? root.targetPath : (root.isSearchResult ? backend.getParentDir(root.targetPath) : backend.currentPath)
            backend.pasteToFolder(dest)
        }
    }

    StyledMenuItem {
        iconGlyph: "🔗"
        text: "Copy Path"
        shortcutText: "Ctrl+Alt+C"
        onTriggered: backend.copyToClipboard(root.targetPath)
    }

    StyledMenuItem {
        iconGlyph: "📑"
        text: "Duplicate Here"
        shortcutText: "Ctrl+D"
        onTriggered: backend.duplicateItem(root.targetPath)
    }

    StyledMenuItem {
        iconGlyph: "✏️"
        text: (backend && backend.selectedPaths && backend.selectedPaths.length > 1)
              ? ("Batch Rename (" + backend.selectedPaths.length + " items)...")
              : "Rename..."
        shortcutText: "F2"
        onTriggered: {
            if (backend && backend.selectedPaths && backend.selectedPaths.length > 1) {
                root.requestBatchRename()
            } else {
                root.openRenameModal()
            }
        }
    }

    MenuSeparator {
        contentItem: Rectangle { implicitHeight: 1; color: Theme.borderDim }
    }

    // 4. WinRAR-Style Extract & Archive Options
    StyledMenuItem {
        visible: root.isArchiveTarget
        iconGlyph: "👁️"
        text: "Inspect Archive (Peek)..."
        font.bold: true
        onTriggered: if (backend) backend.inspectArchiveContents(root.targetPath, "")
    }

    StyledMenuItem {
        visible: root.isArchiveTarget
        iconGlyph: "📂"
        text: "Extract Here"
        font.bold: true
        onTriggered: if (backend) backend.extractArchive(root.targetPath, "here", "")
    }

    StyledMenuItem {
        visible: root.isArchiveTarget
        iconGlyph: "📁"
        text: "Extract to \"" + root.shortExtractSubfolderName + "/\""
        font.bold: true
        onTriggered: if (backend) backend.extractArchive(root.targetPath, "subfolder", "")
    }

    StyledMenuItem {
        visible: root.isArchiveTarget
        iconGlyph: "🧭"
        text: "Extract files... (Choose Folder)"
        onTriggered: if (backend) backend.extractArchive(root.targetPath, "choose", "")
    }

    MenuSeparator {
        visible: root.isArchiveTarget
        contentItem: Rectangle { implicitHeight: 1; color: Theme.borderDim }
    }

    StyledMenu {
        title: "Archive"
        iconGlyph: "📦"

        StyledMenuItem {
            iconGlyph: "📦"
            text: "Add to archive..."
            font.bold: true
            onTriggered: {
                customArchiveNameField.text = root.itemBaseName
                customArchiveDialog.selectedFormat = "zip"
                customArchiveDialog.selectedLevel = 5
                customArchiveDialog.encryptEnabled = false
                customArchiveDialog.encryptNames = false
                customArchivePasswordField.text = ""
                customArchiveDialog.archiveCaps = backend ? backend.getArchiveCapabilities() : ({ has_7z: false, has_zip: false, has_unrar: false })
                customArchiveDialog.open()
                customArchiveNameField.forceActiveFocus()
                customArchiveNameField.selectAll()
            }
        }
        StyledMenuItem {
            iconGlyph: "⚡"
            text: "Add to \"" + root.shortArchiveBaseName + ".zip\""
            onTriggered: if (backend) backend.compressItem(root.targetPath, "zip", root.itemBaseName)
        }
        StyledMenuItem {
            iconGlyph: "⚡"
            text: "Add to \"" + root.shortArchiveBaseName + ".tar.gz\""
            onTriggered: if (backend) backend.compressItem(root.targetPath, "tar.gz", root.itemBaseName)
        }
        StyledMenuItem {
            iconGlyph: "⚡"
            text: "Add to \"" + root.shortArchiveBaseName + ".7z\""
            onTriggered: if (backend) backend.compressItem(root.targetPath, "7z", root.itemBaseName)
        }
    }


    StyledMenuItem {
        iconGlyph: "🛡️"
        text: "Open as Administrator (Root / Polkit)"
        font.bold: true
        onTriggered: if (backend) backend.openAsAdmin(root.targetPath)
    }

    StyledMenuItem {
        iconGlyph: "💻"
        text: "Open Terminal Here"
        visible: root.isDir
        onTriggered: if (backend) backend.openInTerminal(root.targetPath)
    }

    // Media Library & Episode Watch Controls
    StyledMenu {
        title: "Media Library Options"
        iconGlyph: "🎬"
        visible: root.isDir || (backend ? backend.isMediaLibraryView : false)

        StyledMenuItem {
            visible: root.isDir
            iconGlyph: "📺"
            text: "Set Folder as Series/Anime Library"
            onTriggered: if (backend) backend.addMediaLibrary(root.targetPath, "series")
        }
        StyledMenuItem {
            visible: root.isDir
            iconGlyph: "📖"
            text: "Set Folder as Manga Library"
            onTriggered: if (backend) backend.addMediaLibrary(root.targetPath, "manga")
        }
        StyledMenuItem {
            visible: root.isDir && root.isMangaTarget
            iconGlyph: "🖼️"
            text: "Change Manga Poster..."
            onTriggered: root.requestChangeMangaPoster(root.targetPath)
        }
        StyledMenuItem {
            visible: root.isDir && root.isMangaTarget && backend && backend.hasMangaCustomPoster(root.targetPath)
            iconGlyph: "↺"
            text: "Reset Manga Poster to Ch. 1"
            onTriggered: if (backend) backend.resetMangaCustomPoster(root.targetPath)
        }
        StyledMenuItem {
            visible: root.isDir
            iconGlyph: "🎞️"
            text: (backend && backend.isFolderMarkedAsMovie(root.targetPath))
                  ? "Unmark Movie Folder Mode"
                  : "Mark Folder as Movies (No Numbering + Separator)"
            onTriggered: if (backend) backend.toggleMovieFolderStatus(root.targetPath)
        }
        StyledMenuItem {
            visible: !root.isDir && (backend ? backend.isMediaLibraryView : false)
            iconGlyph: "✓"
            text: root.isMangaTarget ? "Mark Chapter as Read" : "Mark Episode/Movie as Watched"
            onTriggered: if (backend) backend.markMediaWatched(root.targetPath, true)
        }
        StyledMenuItem {
            visible: !root.isDir && (backend ? backend.isMediaLibraryView : false)
            iconGlyph: "↺"
            text: root.isMangaTarget ? "Reset Reading Progress" : "Reset Watch Progress"
            onTriggered: if (backend) backend.markMediaWatched(root.targetPath, false)
        }
        StyledMenuItem {
            visible: backend ? (backend.isMediaLibraryView || backend.isMediaHubView) : false
            iconGlyph: "👁️"
            text: "Hide from Media Hub (Until Progress Changes)"
            onTriggered: if (backend) backend.hideFromMediaHub(root.targetPath)
        }
        MenuSeparator {
            contentItem: Rectangle { implicitHeight: 1; color: Theme.borderDim }
        }
        StyledMenuItem {
            iconGlyph: "🧹"
            text: root.isDir ? "Clear Local Cache (Folder & Subfolders)" : "Clear Local Cache & Refresh from Server"
            isDanger: true
            onTriggered: if (backend) backend.clearMediaEntryCache(root.targetPath)
        }
    }

    MenuSeparator {
        contentItem: Rectangle { implicitHeight: 1; color: Theme.borderDim }
    }

    // 5. Trash / Restore / Permanent Delete
    StyledMenuItem {
        visible: root.isInTrash
        iconGlyph: "↩"
        text: "Restore / Revert to Original Location"
        font.bold: true
        onTriggered: if (backend) backend.restoreFromTrash(root.targetPath)
    }

    StyledMenuItem {
        visible: root.isInTrash
        iconGlyph: "🔥"
        text: "Delete Permanently..."
        shortcutText: "Del"
        isDanger: true
        font.bold: true
        onTriggered: root.requestPermanentDelete(root.targetPath)
    }

    StyledMenuItem {
        visible: !root.isInTrash
        iconGlyph: "🗑️"
        text: "Move to Trash"
        shortcutText: "Del"
        isDanger: true
        onTriggered: backend.moveToTrash(root.targetPath)
    }

    MenuSeparator {
        contentItem: Rectangle { implicitHeight: 1; color: Theme.borderDim }
    }

    StyledMenuItem {
        iconGlyph: "ℹ️"
        text: "Properties & Permissions"
        shortcutText: "Alt+Enter"
        onTriggered: root.requestProperties(root.targetPath)
    }

    // Rename Inline Dialog
    Dialog {
        id: renameDialog
        title: "Rename Item"
        anchors.centerIn: Overlay.overlay
        width: Math.min(Math.round(360 * Theme.scaleFactor), Overlay.overlay ? Overlay.overlay.width - 32 : 420)
        padding: 16
        modal: true

        background: Rectangle {
            color: Theme.bgSurface
            border.color: Theme.borderDim
            border.width: 1
            radius: Theme.radiusLarge
        }

        header: Rectangle {
            implicitHeight: Math.round(40 * Theme.scaleFactor)
            height: implicitHeight
            color: Theme.bgCard
            radius: Theme.radiusLarge
            Text {
                anchors.left: parent.left
                anchors.leftMargin: 16
                anchors.verticalCenter: parent.verticalCenter
                text: "✏️ Rename Item"
                color: Theme.textPrimary
                font.pixelSize: Theme.fontSizeMedium
                font.bold: true
            }
        }

        contentItem: ColumnLayout {
            spacing: 12

            TextField {
                id: newNameField
                text: root.targetName
                Layout.fillWidth: true
                color: Theme.textPrimary
                font.pixelSize: Theme.fontSizeNormal
                focus: true
                selectByMouse: true
                background: Rectangle {
                    color: Theme.bgCard
                    radius: Theme.radiusSmall
                    border.color: newNameField.activeFocus ? Theme.accent : Theme.borderDim
                    border.width: 1
                }
                onAccepted: renameDialog.accept()
            }

            RowLayout {
                Layout.fillWidth: true
                spacing: 8
                Item { Layout.fillWidth: true }

                Button {
                    text: "Cancel"
                    onClicked: renameDialog.reject()
                    contentItem: Text {
                        text: parent.text
                        color: Theme.textSecondary
                        font.pixelSize: Theme.fontSizeNormal
                        horizontalAlignment: Text.AlignHCenter
                    }
                    background: Rectangle {
                        implicitWidth: Math.round(78 * Theme.scaleFactor)
                        implicitHeight: Math.round(30 * Theme.scaleFactor)
                        color: parent.hovered ? Theme.bgHover : "transparent"
                        border.color: Theme.borderDim
                        radius: Theme.radiusSmall
                    }
                }

                Button {
                    text: "Rename"
                    onClicked: renameDialog.accept()
                    contentItem: Text {
                        text: parent.text
                        color: "#ffffff"
                        font.bold: true
                        font.pixelSize: Theme.fontSizeNormal
                        horizontalAlignment: Text.AlignHCenter
                    }
                    background: Rectangle {
                        implicitWidth: Math.round(88 * Theme.scaleFactor)
                        implicitHeight: Math.round(30 * Theme.scaleFactor)
                        color: parent.hovered ? Theme.accentHover : Theme.accent
                        radius: Theme.radiusSmall
                    }
                }
            }
        }

        onAccepted: {
            backend.renameItem(root.targetPath, newNameField.text)
        }
    }

    // WinRAR-style "Add to archive..." Modal Dialog (Format, Compression Level & AES-256 Encryption)
    Dialog {
        id: customArchiveDialog
        title: "Add to Archive"
        anchors.centerIn: Overlay.overlay
        width: Math.min(Math.round(450 * Theme.scaleFactor), Overlay.overlay ? Overlay.overlay.width - 32 : 470)
        padding: 16
        modal: true

        property string selectedFormat: "zip"
        property int selectedLevel: 5
        property bool encryptEnabled: false
        property bool encryptNames: false
        property bool showPassword: false
        property var archiveCaps: ({ has_7z: true, has_zip: true, has_unrar: true })
        readonly property bool canEncryptFormat: selectedFormat === "zip" || selectedFormat === "7z"

        background: Rectangle {
            color: Theme.bgSurface
            border.color: Theme.accent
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
                text: "📦 Add to Archive (WinRAR Options)"
                color: Theme.textPrimary
                font.pixelSize: Theme.fontSizeMedium
                font.bold: true
            }
        }

        contentItem: ColumnLayout {
            spacing: 10

            Text {
                text: "Archive Name:"
                color: Theme.textSecondary
                font.pixelSize: Theme.fontSizeSmall
                font.bold: true
            }

            TextField {
                id: customArchiveNameField
                Layout.fillWidth: true
                color: Theme.textPrimary
                font.pixelSize: Theme.fontSizeNormal
                selectByMouse: true
                onAccepted: customArchiveDialog.accept()
                background: Rectangle {
                    implicitHeight: Math.round(32 * Theme.scaleFactor)
                    color: Theme.bgCard
                    radius: Theme.radiusSmall
                    border.color: customArchiveNameField.activeFocus ? Theme.accent : Theme.borderDim
                    border.width: 1
                }
            }

            Text {
                text: "Archive Format:"
                color: Theme.textSecondary
                font.pixelSize: Theme.fontSizeSmall
                font.bold: true
            }

            RowLayout {
                Layout.fillWidth: true
                spacing: 6

                Repeater {
                    model: ["zip", "7z", "tar.gz", "tar.xz"]
                    delegate: Rectangle {
                        readonly property bool isChosen: customArchiveDialog.selectedFormat === modelData
                        Layout.fillWidth: true
                        height: Math.round(28 * Theme.scaleFactor)
                        radius: Theme.radiusSmall
                        color: isChosen ? Theme.accent : Theme.bgCard
                        border.color: isChosen ? Theme.accentHover : Theme.borderDim
                        border.width: 1

                        Text {
                            anchors.centerIn: parent
                            text: "." + modelData.toUpperCase()
                            color: parent.isChosen ? "#ffffff" : Theme.textPrimary
                            font.pixelSize: Theme.fontSizeSmall
                            font.bold: true
                        }

                        MouseArea {
                            anchors.fill: parent
                            cursorShape: Qt.PointingHandCursor
                            onClicked: customArchiveDialog.selectedFormat = modelData
                        }
                    }
                }
            }

            Text {
                text: "Compression Method:"
                color: Theme.textSecondary
                font.pixelSize: Theme.fontSizeSmall
                font.bold: true
            }

            RowLayout {
                Layout.fillWidth: true
                spacing: 5

                Repeater {
                    model: [
                        { lvl: 0, lbl: "Store" },
                        { lvl: 1, lbl: "Fast" },
                        { lvl: 5, lbl: "Normal" },
                        { lvl: 7, lbl: "Max" },
                        { lvl: 9, lbl: "Ultra" }
                    ]
                    delegate: Rectangle {
                        readonly property bool isChosen: customArchiveDialog.selectedLevel === modelData.lvl
                        Layout.fillWidth: true
                        height: Math.round(26 * Theme.scaleFactor)
                        radius: Theme.radiusSmall
                        color: isChosen ? "#350078d4" : Theme.bgCard
                        border.color: isChosen ? Theme.accent : Theme.borderDim
                        border.width: 1

                        Text {
                            anchors.centerIn: parent
                            text: modelData.lbl
                            color: parent.isChosen ? Theme.textPrimary : Theme.textSecondary
                            font.pixelSize: Math.round(9 * Theme.scaleFactor)
                            font.bold: parent.isChosen
                        }

                        MouseArea {
                            anchors.fill: parent
                            cursorShape: Qt.PointingHandCursor
                            onClicked: customArchiveDialog.selectedLevel = modelData.lvl
                        }
                    }
                }
            }

            // Encryption Section (ZIP & 7Z)
            Rectangle {
                visible: customArchiveDialog.canEncryptFormat
                Layout.fillWidth: true
                implicitHeight: encCol.implicitHeight + 16
                radius: Theme.radiusMedium
                color: Theme.bgCard
                border.color: customArchiveDialog.encryptEnabled ? Theme.accent : Theme.borderDim
                border.width: 1

                ColumnLayout {
                    id: encCol
                    anchors.fill: parent
                    anchors.margins: 8
                    spacing: 6

                    RowLayout {
                        Layout.fillWidth: true
                        Text {
                            text: "🔒 Encrypt Archive (AES-256 Password)"
                            color: Theme.textPrimary
                            font.pixelSize: Theme.fontSizeSmall
                            font.bold: true
                            Layout.fillWidth: true
                        }
                        Switch {
                            checked: customArchiveDialog.encryptEnabled
                            onToggled: customArchiveDialog.encryptEnabled = checked
                        }
                    }

                    RowLayout {
                        visible: customArchiveDialog.encryptEnabled
                        Layout.fillWidth: true
                        spacing: 6

                        TextField {
                            id: customArchivePasswordField
                            Layout.fillWidth: true
                            placeholderText: "Enter encryption password..."
                            echoMode: customArchiveDialog.showPassword ? TextInput.Normal : TextInput.Password
                            color: Theme.textPrimary
                            font.pixelSize: Theme.fontSizeSmall
                            selectByMouse: true
                            onAccepted: customArchiveDialog.accept()
                            background: Rectangle {
                                implicitHeight: Math.round(30 * Theme.scaleFactor)
                                color: Theme.bgSurface
                                radius: Theme.radiusSmall
                                border.color: customArchivePasswordField.activeFocus ? Theme.accent : Theme.borderDim
                            }
                        }

                        Button {
                            text: customArchiveDialog.showPassword ? "🙈" : "👁️"
                            onClicked: customArchiveDialog.showPassword = !customArchiveDialog.showPassword
                            background: Rectangle {
                                implicitWidth: Math.round(32 * Theme.scaleFactor)
                                implicitHeight: Math.round(30 * Theme.scaleFactor)
                                color: parent.hovered ? Theme.bgHover : Theme.bgSurface
                                border.color: Theme.borderDim
                                radius: Theme.radiusSmall
                            }
                        }
                    }

                    RowLayout {
                        visible: customArchiveDialog.encryptEnabled && customArchiveDialog.selectedFormat === "7z"
                        Layout.fillWidth: true
                        Text {
                            text: "Encrypt file names (Hide file list inside .7z)"
                            color: Theme.textSecondary
                            font.pixelSize: Math.round(9 * Theme.scaleFactor)
                            Layout.fillWidth: true
                        }
                        Switch {
                            checked: customArchiveDialog.encryptNames
                            onToggled: customArchiveDialog.encryptNames = checked
                        }
                    }
                }
            }

            // Missing Dependency Hint (Small Text)
            Text {
                visible: (!customArchiveDialog.archiveCaps.has_7z && (customArchiveDialog.selectedFormat === "7z" || customArchiveDialog.encryptEnabled))
                Layout.fillWidth: true
                text: "Note: Requires system package '7zip' (7z) for .7z archives and AES-256 encryption."
                color: "#fbbf24"
                font.pixelSize: Math.round(8.5 * Theme.scaleFactor)
                wrapMode: Text.WordWrap
            }

            RowLayout {
                Layout.fillWidth: true
                spacing: 8
                Item { Layout.fillWidth: true }

                Button {
                    text: "Cancel"
                    onClicked: customArchiveDialog.reject()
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
                    text: customArchiveDialog.encryptEnabled ? "🔒 Create Encrypted" : "🗜️ Create Archive"
                    enabled: !customArchiveDialog.encryptEnabled || customArchivePasswordField.text.length > 0
                    onClicked: customArchiveDialog.accept()
                    contentItem: Text {
                        text: parent.text
                        color: parent.enabled ? "#ffffff" : Theme.textTertiary
                        font.bold: true
                        font.pixelSize: Theme.fontSizeNormal
                        horizontalAlignment: Text.AlignHCenter
                    }
                    background: Rectangle {
                        implicitWidth: Math.round(148 * Theme.scaleFactor)
                        implicitHeight: Math.round(32 * Theme.scaleFactor)
                        color: parent.enabled ? (parent.hovered ? Theme.accentHover : Theme.accent) : Theme.bgCard
                        radius: Theme.radiusSmall
                    }
                }
            }
        }

        onAccepted: {
            if (backend) {
                backend.compressItemAdvanced(
                    root.targetPath,
                    customArchiveDialog.selectedFormat,
                    customArchiveNameField.text,
                    customArchiveDialog.selectedLevel,
                    customArchiveDialog.encryptEnabled ? customArchivePasswordField.text : "",
                    customArchiveDialog.encryptEnabled && customArchiveDialog.encryptNames
                )
            }
        }
    }
}

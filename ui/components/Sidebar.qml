import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import ".."

Rectangle {
    id: root
    color: Theme.bgSidebar

    LayoutMirroring.enabled: false
    LayoutMirroring.childrenInherit: false

    property var appWindow: null
    property bool compactMode: false
    property var quickAccessList: backend ? backend.getQuickAccessLocations() : []
    property var drivesList: backend ? backend.getDrives() : []

    Connections {
        target: backend
        function onSidebarUpdated() {
            if (!backend) return
            root.quickAccessList = backend.getQuickAccessLocations()
            root.drivesList = backend.getDrives()
        }
    }

    StyledMenu {
        id: sidebarItemMenu
        property string targetPath: ""
        property bool isMounted: true
        property string devicePath: ""

        StyledMenuItem {
            visible: !sidebarItemMenu.isMounted
            iconGlyph: "💽"
            text: "Mount & Open Drive"
            font.bold: true
            onTriggered: if (backend) backend.mountDrive(sidebarItemMenu.targetPath, true)
        }
        StyledMenuItem {
            visible: !sidebarItemMenu.isMounted
            iconGlyph: "🔌"
            text: "Mount Only"
            onTriggered: if (backend) backend.mountDrive(sidebarItemMenu.targetPath, false)
        }
        StyledMenuItem {
            visible: sidebarItemMenu.isMounted
            iconGlyph: "📂"
            text: "Open"
            font.bold: true
            onTriggered: if (backend) backend.openEntry(sidebarItemMenu.targetPath)
        }
        StyledMenuItem {
            visible: sidebarItemMenu.isMounted
            iconGlyph: "➕"
            text: "Open in New Tab"
            onTriggered: if (backend) backend.addTab(sidebarItemMenu.targetPath)
        }
        StyledMenuItem {
            visible: sidebarItemMenu.isMounted && sidebarItemMenu.targetPath !== "recent://" && sidebarItemMenu.targetPath !== "trash://" && sidebarItemMenu.targetPath !== "favorites://" && sidebarItemMenu.targetPath !== "mediahub://"
            iconGlyph: "📊"
            text: "Storage Analyzer (Largest Items)"
            font.bold: true
            onTriggered: if (backend) backend.openStorageAnalyzer(sidebarItemMenu.targetPath)
        }
        StyledMenuItem {
            visible: sidebarItemMenu.isMounted && sidebarItemMenu.targetPath !== "recent://" && sidebarItemMenu.targetPath !== "trash://" && sidebarItemMenu.targetPath !== "favorites://" && sidebarItemMenu.targetPath !== "mediahub://"
            iconGlyph: "💻"
            text: "Open in Terminal"
            onTriggered: if (backend) backend.openInTerminal(sidebarItemMenu.targetPath)
        }
        StyledMenuItem {
            visible: sidebarItemMenu.isMounted && sidebarItemMenu.targetPath !== "/" && (sidebarItemMenu.targetPath.startsWith("/run/media") || sidebarItemMenu.targetPath.startsWith("/media") || sidebarItemMenu.targetPath.startsWith("/mnt") || sidebarItemMenu.devicePath !== "")
            iconGlyph: "⏏"
            text: "Unmount / Eject Drive"
            onTriggered: if (backend) backend.unmountDrive(sidebarItemMenu.devicePath !== "" ? sidebarItemMenu.devicePath : sidebarItemMenu.targetPath)
        }
        MenuSeparator {
            visible: sidebarItemMenu.targetPath !== "recent://" && sidebarItemMenu.targetPath !== "trash://" && sidebarItemMenu.targetPath !== "favorites://" && sidebarItemMenu.targetPath !== "mediahub://"
            contentItem: Rectangle { implicitHeight: 1; color: Theme.borderDim }
        }
        StyledMenuItem {
            visible: sidebarItemMenu.targetPath !== "recent://" && sidebarItemMenu.targetPath !== "trash://" && sidebarItemMenu.targetPath !== "favorites://" && sidebarItemMenu.targetPath !== "mediahub://"
            iconGlyph: "👁️"
            text: "Hide from Sidebar"
            isDanger: true
            onTriggered: if (backend) backend.hideSidebarItem(sidebarItemMenu.targetPath)
        }
    }

    component SidebarEntry: Rectangle {
        id: entryRoot
        property string itemName: ""
        property string itemPath: ""
        property string itemIcon: "📁"
        property string usageText: ""
        property real usageRatio: -1.0
        property bool isMounted: true
        property string devicePath: ""
        property bool isFav: false
        property int idxInSection: -1
        property int sectionTotal: 0

        readonly property bool isCurrent: (backend ? backend.currentPath : "") === itemPath
        readonly property bool hasDriveBar: !root.compactMode && usageRatio >= 0.0 && usageText !== ""
        Layout.fillWidth: true
        implicitHeight: Math.round((hasDriveBar ? 46 : 32) * Theme.scaleFactor)
        radius: Theme.radiusMedium
        color: dropTarget.containsDrag
               ? "#380078d4"
               : (isCurrent ? Theme.bgSelected : (rowMouse.containsMouse ? Theme.bgHover : "transparent"))
        border.color: dropTarget.containsDrag ? Theme.accent : (isCurrent ? Theme.borderFocus : "transparent")
        border.width: dropTarget.containsDrag || isCurrent ? 1 : 0

        ColumnLayout {
            anchors.fill: parent
            anchors.leftMargin: root.compactMode ? 0 : 10
            anchors.rightMargin: root.compactMode ? 0 : 8
            anchors.topMargin: entryRoot.hasDriveBar ? 5 : 0
            anchors.bottomMargin: entryRoot.hasDriveBar ? 5 : 0
            spacing: 4

            RowLayout {
                Layout.fillWidth: true
                Layout.fillHeight: true
                spacing: 8

                Item {
                    Layout.preferredWidth: root.compactMode ? entryRoot.width : Math.round(20 * Theme.scaleFactor)
                    Layout.fillHeight: true

                    Image {
                        anchors.centerIn: parent
                        width: Math.round(18 * Theme.scaleFactor)
                        height: Math.round(18 * Theme.scaleFactor)
                        visible: entryRoot.itemIcon.indexOf("/") !== -1 || entryRoot.itemIcon.indexOf(".") !== -1
                        source: visible ? ("file://" + entryRoot.itemIcon) : ""
                        fillMode: Image.PreserveAspectFit
                        sourceSize.width: Math.round(width * Screen.devicePixelRatio * 2.0)
                        sourceSize.height: Math.round(height * Screen.devicePixelRatio * 2.0)
                        smooth: true
                        mipmap: true
                    }

                    Text {
                        anchors.centerIn: parent
                        visible: entryRoot.itemIcon.indexOf("/") === -1 && entryRoot.itemIcon.indexOf(".") === -1
                        text: entryRoot.itemIcon
                        font.pixelSize: Theme.fontSizeMedium
                    }
                }

                Text {
                    visible: !root.compactMode
                    Layout.fillWidth: true
                    text: entryRoot.itemName
                    color: entryRoot.isCurrent ? Theme.textPrimary : (entryRoot.isMounted ? Theme.textSecondary : Theme.textTertiary)
                    opacity: entryRoot.isMounted ? 1.0 : 0.85
                    font.pixelSize: Theme.fontSizeNormal
                    font.bold: entryRoot.isCurrent
                    horizontalAlignment: Text.AlignLeft
                    elide: Text.ElideRight
                }

                Rectangle {
                    visible: !root.compactMode && !entryRoot.isMounted
                    implicitWidth: mntBadgeTxt.implicitWidth + 10
                    implicitHeight: Math.round(18 * Theme.scaleFactor)
                    radius: Theme.radiusSmall
                    color: rowMouse.containsMouse ? Theme.accent : "#22ffffff"
                    border.color: rowMouse.containsMouse ? Theme.accentHover : Theme.borderDim
                    border.width: 1

                    Text {
                        id: mntBadgeTxt
                        anchors.centerIn: parent
                        text: rowMouse.containsMouse ? "Mount" : (entryRoot.usageText.replace("Unmounted • ", "") || "Mount")
                        color: rowMouse.containsMouse ? "#ffffff" : Theme.textSecondary
                        font.pixelSize: Math.round(8.5 * Theme.scaleFactor)
                        font.bold: true
                    }
                }

                Text {
                    visible: entryRoot.hasDriveBar
                    text: entryRoot.usageText
                    color: Theme.textTertiary
                    font.pixelSize: Math.round(8.5 * Theme.scaleFactor)
                    font.bold: true
                }
            }

            // Drive Capacity Progress Bar (e.g. 344GB/1TB)
            Rectangle {
                visible: entryRoot.hasDriveBar
                Layout.fillWidth: true
                height: Math.round(4.5 * Theme.scaleFactor)
                radius: height / 2
                color: "#26ffffff"
                clip: true

                Rectangle {
                    width: parent.width * Math.min(1.0, Math.max(0.03, entryRoot.usageRatio))
                    height: parent.height
                    radius: parent.radius
                    color: entryRoot.usageRatio > 0.90 ? "#f87171" : (entryRoot.usageRatio > 0.78 ? "#f59e0b" : Theme.accent)
                }
            }
        }

        MouseArea {
            id: rowMouse
            anchors.fill: parent
            hoverEnabled: true
            acceptedButtons: Qt.LeftButton | Qt.RightButton | Qt.MiddleButton
            cursorShape: Qt.PointingHandCursor
            onClicked: function(mouse) {
                if (!backend) return
                if (mouse.button === Qt.MiddleButton) {
                    if (entryRoot.isMounted) {
                        backend.addTab(entryRoot.itemPath)
                    } else {
                        backend.mountDrive(entryRoot.itemPath, true)
                    }
                } else if (mouse.button === Qt.RightButton) {
                    sidebarItemMenu.targetPath = entryRoot.itemPath
                    sidebarItemMenu.isMounted = entryRoot.isMounted
                    sidebarItemMenu.devicePath = entryRoot.devicePath
                    sidebarItemMenu.popup(entryRoot, mouse.x + 2, mouse.y + 2)
                } else {
                    backend.openEntry(entryRoot.itemPath)
                }
            }
        }

        DropArea {
            id: dropTarget
            anchors.fill: parent
            onDropped: function(drop) {
                var urls = []
                if (drop.hasUrls) {
                    for (var i = 0; i < drop.urls.length; i++) urls.push(drop.urls[i].toString())
                } else if (drop.text && drop.text.trim() !== "") {
                    urls = drop.text.trim().split(/\r?\n/)
                }
                if (urls.length > 0) {
                    if (entryRoot.itemPath === "favorites://") {
                        for (var j = 0; j < urls.length; j++) {
                            var cleanP = urls[j].replace("file://", "")
                            backend.addToFavorites(cleanP)
                        }
                        drop.acceptProposedAction()
                    } else if (root.appWindow) {
                        var winPt = entryRoot.mapToItem(root.appWindow.contentItem, drop.x, drop.y)
                        root.appWindow.requestSmartDrop(urls, entryRoot.itemPath, winPt.x, winPt.y)
                        drop.acceptProposedAction()
                    }
                }
            }
        }
    }

    Flickable {
        id: sideFlick
        anchors.fill: parent
        anchors.margins: root.compactMode ? 4 : 8
        contentWidth: width
        contentHeight: sideCol.implicitHeight + 12
        clip: true
        boundsBehavior: Flickable.StopAtBounds

        SmoothScroll { target: sideFlick; orientation: Qt.Vertical }

        ColumnLayout {
            id: sideCol
            width: sideFlick.width
            spacing: 3

            // UNIFIED QUICK ACCESS SECTION (Fully Reorderable & Hideable in Settings)
            Text {
                visible: !root.compactMode && root.quickAccessList.length > 0
                text: "  QUICK ACCESS"
                color: Theme.textTertiary
                font.pixelSize: Math.round(9.5 * Theme.scaleFactor)
                font.bold: true
                font.letterSpacing: 0.7
            }

            Repeater {
                model: root.quickAccessList
                delegate: SidebarEntry {
                    itemName: modelData.name
                    itemPath: modelData.path
                    itemIcon: modelData.icon
                }
            }

            // DRIVES & MOUNTS SECTION
            Rectangle {
                visible: root.drivesList.length > 0
                Layout.fillWidth: true
                height: 1
                color: Theme.borderDim
                Layout.topMargin: 4
                Layout.bottomMargin: 4
            }

            Text {
                visible: !root.compactMode && root.drivesList.length > 0
                text: "  DRIVES & MOUNTS"
                color: Theme.textTertiary
                font.pixelSize: Math.round(9.5 * Theme.scaleFactor)
                font.bold: true
                font.letterSpacing: 0.7
            }

            Repeater {
                model: root.drivesList
                delegate: SidebarEntry {
                    itemName: modelData.name
                    itemPath: modelData.path
                    itemIcon: modelData.icon
                    usageText: modelData.usage_text || ""
                    usageRatio: modelData.usage_ratio !== undefined ? modelData.usage_ratio : -1.0
                    isMounted: modelData.mounted !== false
                    devicePath: modelData.device || ""
                }
            }
        }
    }
}

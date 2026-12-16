import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import ".."

Dialog {
    id: root
    title: "Inspect Archive"
    modal: true
    anchors.centerIn: Overlay.overlay
    width: Overlay.overlay ? Math.min(Math.round(740 * Theme.scaleFactor), Overlay.overlay.width - 24) : 760
    height: Overlay.overlay ? Math.min(Math.round(540 * Theme.scaleFactor), Overlay.overlay.height - 24) : 560
    padding: 0

    property string archivePath: ""
    property string archiveName: ""
    property var entriesList: []
    property int itemCount: 0
    property string totalSize: "0 B"
    property string packedSize: "-"
    property bool isEncrypted: false
    property bool needsPassword: false
    property string errorMsg: ""

    function loadPeekData(data) {
        archivePath = data.archive_path || ""
        archiveName = data.archive_name || ""
        entriesList = data.entries || []
        itemCount = data.item_count || 0
        totalSize = data.total_size || "0 B"
        packedSize = data.packed_size || "-"
        isEncrypted = Boolean(data.is_encrypted)
        needsPassword = Boolean(data.needs_password)
        errorMsg = data.error || ""
        peekFilterField.text = ""
        if (!root.visible) {
            root.open()
        }
        if (needsPassword) {
            peekPwdField.forceActiveFocus()
        }
    }

    background: Rectangle {
        color: Theme.bgSurface
        border.color: Theme.accent
        border.width: 1
        radius: Theme.radiusLarge
        clip: true
    }

    header: Rectangle {
        height: Math.round(46 * Theme.scaleFactor)
        color: "#16161b"

        RowLayout {
            anchors.fill: parent
            anchors.leftMargin: 16
            anchors.rightMargin: 14
            spacing: 10

            Text {
                text: (root.isEncrypted ? "🔒 " : "📦 ") + root.archiveName
                color: Theme.textPrimary
                font.pixelSize: Theme.fontSizeTitle
                font.bold: true
                elide: Text.ElideMiddle
                Layout.fillWidth: true
            }

            Text {
                text: root.itemCount + " items  •  " + root.totalSize + (root.packedSize !== "-" ? (" (Packed: " + root.packedSize + ")") : "")
                color: Theme.textSecondary
                font.pixelSize: Theme.fontSizeSmall
                font.bold: true
            }

            Rectangle {
                width: Math.round(26 * Theme.scaleFactor)
                height: Math.round(26 * Theme.scaleFactor)
                radius: Theme.radiusSmall
                color: closePeekMouse.containsMouse ? "#35f87171" : "transparent"
                Text {
                    anchors.centerIn: parent
                    text: "✕"
                    color: closePeekMouse.containsMouse ? Theme.textDanger : Theme.textSecondary
                    font.bold: true
                }
                MouseArea {
                    id: closePeekMouse
                    anchors.fill: parent
                    hoverEnabled: true
                    cursorShape: Qt.PointingHandCursor
                    onClicked: root.close()
                }
            }
        }
    }

    ColumnLayout {
        anchors.fill: parent
        anchors.margins: 14
        spacing: 10

        // Password Unlock Bar (For header-encrypted .7z/.rar archives)
        Rectangle {
            visible: root.needsPassword
            Layout.fillWidth: true
            implicitHeight: Math.round(44 * Theme.scaleFactor)
            radius: Theme.radiusMedium
            color: "#28f59e0b"
            border.color: "#f59e0b"

            RowLayout {
                anchors.fill: parent
                anchors.leftMargin: 12
                anchors.rightMargin: 10
                spacing: 8

                Text {
                    text: "🔒 Header-encrypted archive:"
                    color: "#fbbf24"
                    font.bold: true
                    font.pixelSize: Theme.fontSizeSmall
                }
                TextField {
                    id: peekPwdField
                    Layout.fillWidth: true
                    placeholderText: "Enter password to list contents..."
                    echoMode: TextInput.Password
                    color: Theme.textPrimary
                    font.pixelSize: Theme.fontSizeSmall
                    selectByMouse: true
                    onAccepted: if (backend) backend.inspectArchiveContents(root.archivePath, text)
                    background: Rectangle {
                        implicitHeight: Math.round(28 * Theme.scaleFactor)
                        color: Theme.bgCard
                        radius: Theme.radiusSmall
                        border.color: Theme.borderDim
                    }
                }
                Button {
                    text: "🔓 Unlock"
                    onClicked: if (backend) backend.inspectArchiveContents(root.archivePath, peekPwdField.text)
                    contentItem: Text { text: parent.text; color: "#ffffff"; font.bold: true; font.pixelSize: Theme.fontSizeSmall; horizontalAlignment: Text.AlignHCenter }
                    background: Rectangle {
                        implicitWidth: Math.round(85 * Theme.scaleFactor)
                        implicitHeight: Math.round(28 * Theme.scaleFactor)
                        color: parent.hovered ? Theme.accentHover : Theme.accent
                        radius: Theme.radiusSmall
                    }
                }
            }
        }

        // Filter Bar
        TextField {
            id: peekFilterField
            visible: !root.needsPassword && root.errorMsg === ""
            Layout.fillWidth: true
            placeholderText: "🔍 Filter files inside archive..."
            color: Theme.textPrimary
            font.pixelSize: Theme.fontSizeSmall
            selectByMouse: true
            background: Rectangle {
                implicitHeight: Math.round(30 * Theme.scaleFactor)
                color: Theme.bgCard
                radius: Theme.radiusSmall
                border.color: peekFilterField.activeFocus ? Theme.accent : Theme.borderDim
            }
        }

        // Contents List
        Rectangle {
            Layout.fillWidth: true
            Layout.fillHeight: true
            color: Theme.bgBase
            radius: Theme.radiusMedium
            border.color: Theme.borderDim
            clip: true

            Text {
                anchors.centerIn: parent
                visible: root.errorMsg !== ""
                text: "⚠️ " + root.errorMsg
                color: Theme.textDanger
                font.pixelSize: Theme.fontSizeNormal
            }

            ListView {
                anchors.fill: parent
                anchors.margins: 6
                visible: root.errorMsg === "" && !root.needsPassword
                spacing: 3
                clip: true
                ScrollBar.vertical: ScrollBar { policy: ScrollBar.AsNeeded }

                model: {
                    var q = peekFilterField.text.trim().toLowerCase()
                    var all = root.entriesList || []
                    if (q === "") return all
                    var out = []
                    for (var i = 0; i < all.length; i++) {
                        if (all[i].rel_path.toLowerCase().indexOf(q) !== -1) {
                            out.push(all[i])
                        }
                    }
                    return out
                }

                delegate: Rectangle {
                    width: ListView.view.width - 6
                    height: Math.round(30 * Theme.scaleFactor)
                    radius: Theme.radiusSmall
                    color: peekRowM.containsMouse ? Theme.bgHover : Theme.bgCard
                    border.color: Theme.borderDim

                    RowLayout {
                        anchors.fill: parent
                        anchors.leftMargin: 10
                        anchors.rightMargin: 10
                        spacing: 8

                        Text {
                            text: modelData.is_dir ? "📁" : (modelData.encrypted ? "🔒" : "📄")
                            font.pixelSize: Theme.fontSizeSmall
                        }
                        Text {
                            Layout.fillWidth: true
                            text: modelData.rel_path
                            color: Theme.textPrimary
                            font.family: "monospace"
                            font.pixelSize: Theme.fontSizeSmall
                            elide: Text.ElideMiddle
                        }
                        Text {
                            text: modelData.size
                            color: Theme.textSecondary
                            font.pixelSize: Theme.fontSizeSmall
                            Layout.preferredWidth: Math.round(75 * Theme.scaleFactor)
                            horizontalAlignment: Text.AlignRight
                        }
                    }

                    MouseArea {
                        id: peekRowM
                        anchors.fill: parent
                        hoverEnabled: true
                    }
                }
            }
        }

        // Bottom Extract Actions
        RowLayout {
            Layout.fillWidth: true
            spacing: 8

            Button {
                text: "📂 Extract Here"
                onClicked: {
                    if (backend && root.archivePath !== "") {
                        backend.extractArchiveWithPassword(root.archivePath, "here", "", peekPwdField.text)
                    }
                    root.close()
                }
                contentItem: Text { text: parent.text; color: "#ffffff"; font.bold: true; font.pixelSize: Theme.fontSizeSmall; horizontalAlignment: Text.AlignHCenter }
                background: Rectangle {
                    implicitWidth: Math.round(125 * Theme.scaleFactor)
                    implicitHeight: Math.round(32 * Theme.scaleFactor)
                    color: parent.hovered ? Theme.accentHover : Theme.accent
                    radius: Theme.radiusMedium
                }
            }

            Button {
                text: "📁 Extract to Subfolder"
                onClicked: {
                    if (backend && root.archivePath !== "") {
                        backend.extractArchiveWithPassword(root.archivePath, "subfolder", "", peekPwdField.text)
                    }
                    root.close()
                }
                contentItem: Text { text: parent.text; color: Theme.textPrimary; font.bold: true; font.pixelSize: Theme.fontSizeSmall; horizontalAlignment: Text.AlignHCenter }
                background: Rectangle {
                    implicitWidth: Math.round(155 * Theme.scaleFactor)
                    implicitHeight: Math.round(32 * Theme.scaleFactor)
                    color: parent.hovered ? Theme.bgHover : Theme.bgCard
                    border.color: Theme.borderDim
                    radius: Theme.radiusMedium
                }
            }

            Item { Layout.fillWidth: true }

            Button {
                text: "Close"
                onClicked: root.close()
                contentItem: Text { text: parent.text; color: Theme.textSecondary; font.pixelSize: Theme.fontSizeSmall; horizontalAlignment: Text.AlignHCenter }
                background: Rectangle {
                    implicitWidth: Math.round(78 * Theme.scaleFactor)
                    implicitHeight: Math.round(32 * Theme.scaleFactor)
                    color: parent.hovered ? Theme.bgHover : "transparent"
                    border.color: Theme.borderDim
                    radius: Theme.radiusMedium
                }
            }
        }
    }
}

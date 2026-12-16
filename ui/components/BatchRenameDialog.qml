import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import ".."

Dialog {
    id: root
    title: "Batch Rename (Anime & Series)"
    modal: true
    anchors.centerIn: Overlay.overlay
    width: Overlay.overlay ? Math.min(Math.round(760 * Theme.scaleFactor), Overlay.overlay.width - 24) : 780
    height: Overlay.overlay ? Math.min(Math.round(560 * Theme.scaleFactor), Overlay.overlay.height - 24) : 580
    padding: 0

    property var targetPaths: []
    property var previewItems: []

    function openForPaths(pathsList) {
        if (!pathsList || pathsList.length === 0) return
        targetPaths = pathsList.slice()
        var firstP = String(pathsList[0])
        var parts = firstP.split("/")
        var parentName = parts.length >= 2 ? parts[parts.length - 2] : ""
        titleInput.text = parentName
        seasonSpin.value = 1
        stripGroupCheck.checked = true
        updatePreview()
        root.open()
    }

    function updatePreview() {
        if (!backend || targetPaths.length === 0) {
            previewItems = []
            return
        }
        previewItems = backend.previewBatchRename(
            targetPaths,
            patternInput.text,
            titleInput.text,
            seasonSpin.value,
            stripGroupCheck.checked
        )
    }

    function insertTag(tagStr) {
        patternInput.insert(patternInput.cursorPosition, tagStr)
        patternInput.forceActiveFocus()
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
                text: "✏️  Batch Rename — " + root.targetPaths.length + " Selected Item(s)"
                color: Theme.textPrimary
                font.pixelSize: Theme.fontSizeTitle
                font.bold: true
                Layout.fillWidth: true
            }

            Rectangle {
                width: Math.round(26 * Theme.scaleFactor)
                height: Math.round(26 * Theme.scaleFactor)
                radius: Theme.radiusSmall
                color: closeBrMouse.containsMouse ? "#35f87171" : "transparent"
                Text {
                    anchors.centerIn: parent
                    text: "✕"
                    color: closeBrMouse.containsMouse ? Theme.textDanger : Theme.textSecondary
                    font.bold: true
                }
                MouseArea {
                    id: closeBrMouse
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

        // Row 1: Show Title + Season + Strip [Group]
        RowLayout {
            Layout.fillWidth: true
            spacing: 10

            ColumnLayout {
                Layout.fillWidth: true
                spacing: 3
                Text { text: "Show / Anime Title:"; color: Theme.textSecondary; font.pixelSize: Theme.fontSizeSmall; font.bold: true }
                TextField {
                    id: titleInput
                    Layout.fillWidth: true
                    placeholderText: "Defaults to folder name..."
                    color: Theme.textPrimary
                    font.pixelSize: Theme.fontSizeNormal
                    selectByMouse: true
                    onTextChanged: root.updatePreview()
                    background: Rectangle {
                        implicitHeight: Math.round(30 * Theme.scaleFactor)
                        color: Theme.bgCard
                        radius: Theme.radiusSmall
                        border.color: titleInput.activeFocus ? Theme.accent : Theme.borderDim
                    }
                }
            }

            ColumnLayout {
                spacing: 3
                Text { text: "Season:"; color: Theme.textSecondary; font.pixelSize: Theme.fontSizeSmall; font.bold: true }
                SpinBox {
                    id: seasonSpin
                    from: 0
                    to: 99
                    value: 1
                    editable: true
                    implicitWidth: Math.round(92 * Theme.scaleFactor)
                    implicitHeight: Math.round(30 * Theme.scaleFactor)
                    onValueChanged: root.updatePreview()
                }
            }

            ColumnLayout {
                spacing: 3
                Text { text: "Strip [Group]:"; color: Theme.textSecondary; font.pixelSize: Theme.fontSizeSmall; font.bold: true }
                Switch {
                    id: stripGroupCheck
                    checked: true
                    onToggled: root.updatePreview()
                }
            }
        }

        // Row 2: Pattern Chips
        Flow {
            Layout.fillWidth: true
            spacing: 5
            Repeater {
                model: [
                    "{title}", "S{season:02d}", "E{ep:02d}", "E{ep:03d}",
                    "{resolution}", "{source}", "{codec}", "{crc}", "{orig}", "{ext}"
                ]
                delegate: Rectangle {
                    implicitWidth: chipLbl.implicitWidth + 12
                    height: Math.round(23 * Theme.scaleFactor)
                    radius: Theme.radiusSmall
                    color: chipM.containsMouse ? "#380078d4" : "#1f0078d4"
                    border.color: "#550078d4"
                    border.width: 1

                    Text {
                        id: chipLbl
                        anchors.centerIn: parent
                        text: "+ " + modelData
                        color: "#38bdf8"
                        font.family: "monospace"
                        font.pixelSize: Math.round(8.8 * Theme.scaleFactor)
                        font.bold: true
                    }
                    MouseArea {
                        id: chipM
                        anchors.fill: parent
                        hoverEnabled: true
                        cursorShape: Qt.PointingHandCursor
                        onClicked: root.insertTag(modelData)
                    }
                }
            }
        }

        // Row 3: Pattern Input + Quick Presets
        RowLayout {
            Layout.fillWidth: true
            spacing: 8
            Text { text: "Pattern:"; color: Theme.textSecondary; font.pixelSize: Theme.fontSizeSmall; font.bold: true }
            TextField {
                id: patternInput
                Layout.fillWidth: true
                text: "{title} S{season:02d}E{ep:02d}{ext}"
                color: Theme.textPrimary
                font.family: "monospace"
                font.pixelSize: Theme.fontSizeSmall
                selectByMouse: true
                onTextChanged: root.updatePreview()
                background: Rectangle {
                    implicitHeight: Math.round(30 * Theme.scaleFactor)
                    color: Theme.bgCard
                    radius: Theme.radiusSmall
                    border.color: patternInput.activeFocus ? Theme.accent : Theme.borderDim
                }
            }
        }

        Flow {
            Layout.fillWidth: true
            spacing: 5
            Repeater {
                model: [
                    { lbl: "S01E01", pat: "{title} S{season:02d}E{ep:02d}{ext}" },
                    { lbl: "S01E01 [1080P]", pat: "{title} S{season:02d}E{ep:02d} [{resolution}]{ext}" },
                    { lbl: "Anime - 01", pat: "{title} - {ep:02d}{ext}" },
                    { lbl: "E001 [1080P HEVC]", pat: "{title} E{ep:03d} [{resolution} {codec}]{ext}" }
                ]
                delegate: Rectangle {
                    implicitWidth: preLbl.implicitWidth + 12
                    height: Math.round(22 * Theme.scaleFactor)
                    radius: Theme.radiusSmall
                    color: patternInput.text === modelData.pat ? Theme.accent : Theme.bgCard
                    border.color: Theme.borderDim
                    Text {
                        id: preLbl
                        anchors.centerIn: parent
                        text: modelData.lbl
                        color: patternInput.text === modelData.pat ? "#ffffff" : Theme.textSecondary
                        font.pixelSize: Math.round(8.5 * Theme.scaleFactor)
                        font.bold: patternInput.text === modelData.pat
                    }
                    MouseArea {
                        anchors.fill: parent
                        cursorShape: Qt.PointingHandCursor
                        onClicked: patternInput.text = modelData.pat
                    }
                }
            }
        }

        // Live Preview List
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
                model: root.previewItems
                ScrollBar.vertical: ScrollBar { policy: ScrollBar.AsNeeded }

                delegate: Rectangle {
                    width: ListView.view.width - 6
                    height: Math.round(32 * Theme.scaleFactor)
                    radius: Theme.radiusSmall
                    color: Theme.bgCard
                    border.color: modelData.changed ? "#3810b981" : Theme.borderDim

                    RowLayout {
                        anchors.fill: parent
                        anchors.leftMargin: 10
                        anchors.rightMargin: 10
                        spacing: 10

                        Text {
                            Layout.fillWidth: true
                            Layout.preferredWidth: 1
                            text: modelData.orig_name
                            color: Theme.textTertiary
                            font.pixelSize: Theme.fontSizeSmall
                            elide: Text.ElideMiddle
                        }

                        Text {
                            text: "→"
                            color: modelData.changed ? "#34d399" : Theme.textTertiary
                            font.bold: true
                        }

                        Text {
                            Layout.fillWidth: true
                            Layout.preferredWidth: 1
                            text: modelData.new_name
                            color: modelData.changed ? "#34d399" : Theme.textSecondary
                            font.pixelSize: Theme.fontSizeSmall
                            font.bold: modelData.changed
                            elide: Text.ElideMiddle
                        }
                    }
                }
            }
        }

        RowLayout {
            Layout.fillWidth: true
            spacing: 8
            Item { Layout.fillWidth: true }

            Button {
                text: "Cancel"
                onClicked: root.close()
                contentItem: Text { text: parent.text; color: Theme.textSecondary; font.pixelSize: Theme.fontSizeNormal; horizontalAlignment: Text.AlignHCenter }
                background: Rectangle {
                    implicitWidth: Math.round(80 * Theme.scaleFactor)
                    implicitHeight: Math.round(34 * Theme.scaleFactor)
                    color: parent.hovered ? Theme.bgHover : "transparent"
                    border.color: Theme.borderDim
                    radius: Theme.radiusMedium
                }
            }

            Button {
                text: "✔ Apply Batch Rename"
                enabled: root.previewItems.length > 0
                onClicked: {
                    if (backend) {
                        backend.executeBatchRename(root.previewItems)
                    }
                    root.close()
                }
                contentItem: Text { text: parent.text; color: "#ffffff"; font.bold: true; font.pixelSize: Theme.fontSizeNormal; horizontalAlignment: Text.AlignHCenter }
                background: Rectangle {
                    implicitWidth: Math.round(168 * Theme.scaleFactor)
                    implicitHeight: Math.round(34 * Theme.scaleFactor)
                    color: parent.hovered ? Theme.accentHover : Theme.accent
                    radius: Theme.radiusMedium
                }
            }
        }
    }
}

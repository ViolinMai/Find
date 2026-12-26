import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import ".."

Dialog {
    id: root
    title: "Font Already Installed"
    modal: true
    anchors.centerIn: Overlay.overlay
    width: Math.min(Math.round(500 * Theme.scaleFactor), Overlay.overlay ? Overlay.overlay.width - 28 : 540)
    padding: Math.round(16 * Theme.scaleFactor)
    closePolicy: Popup.CloseOnEscape

    property string destDir: ""
    property var cleanFiles: []
    property var conflictsList: []
    property int currentIdx: 0
    property var decisions: []
    property bool applyToAll: false

    readonly property var currentConflict: (conflictsList && currentIdx >= 0 && currentIdx < conflictsList.length)
                                           ? conflictsList[currentIdx]
                                           : null
    readonly property int remainingCount: Math.max(0, (conflictsList ? conflictsList.length : 0) - currentIdx)

    function openWithPlan(payload) {
        destDir = String(payload.dest_dir || "")
        cleanFiles = payload.clean_files || []
        conflictsList = payload.conflicts || []
        currentIdx = 0
        decisions = []
        applyToAll = false
        if (conflictsList.length === 0) {
            finalizeAndExecute()
            return
        }
        root.open()
    }

    function applyChoice(action) {
        if (!currentConflict) return
        if (applyToAll) {
            for (var i = currentIdx; i < conflictsList.length; i++) {
                decisions.push({
                    src: conflictsList[i].src,
                    action: action
                })
            }
            currentIdx = conflictsList.length
            finalizeAndExecute()
            return
        }
        decisions.push({
            src: currentConflict.src,
            action: action
        })
        currentIdx += 1
        if (currentIdx >= conflictsList.length) {
            finalizeAndExecute()
        }
    }

    function finalizeAndExecute() {
        var finalPlan = []
        for (var i = 0; i < cleanFiles.length; i++) {
            finalPlan.push({
                src: cleanFiles[i],
                action: "install"
            })
        }
        for (var j = 0; j < decisions.length; j++) {
            finalPlan.push(decisions[j])
        }
        root.close()
        if (backend && finalPlan.length > 0) {
            backend.executeFontInstallPlan(finalPlan, destDir)
        }
    }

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
            spacing: 8

            Text {
                text: "🔤 Font Already Installed"
                color: Theme.textPrimary
                font.pixelSize: Theme.fontSizeMedium
                font.bold: true
                Layout.fillWidth: true
            }

            Rectangle {
                visible: root.conflictsList.length > 1
                implicitWidth: cntLbl.implicitWidth + 12
                implicitHeight: Math.round(20 * Theme.scaleFactor)
                radius: height / 2
                color: Qt.rgba(Theme.accent.r, Theme.accent.g, Theme.accent.b, 0.22)
                border.color: Theme.accent
                border.width: 1

                Text {
                    id: cntLbl
                    anchors.centerIn: parent
                    text: "Conflict " + (root.currentIdx + 1) + " of " + root.conflictsList.length
                    color: Theme.textPrimary
                    font.pixelSize: Math.round(9 * Theme.scaleFactor)
                    font.bold: true
                }
            }
        }
    }

    contentItem: ColumnLayout {
        spacing: Math.round(12 * Theme.scaleFactor)

        Rectangle {
            Layout.fillWidth: true
            implicitHeight: infoCol.implicitHeight + Math.round(20 * Theme.scaleFactor)
            radius: Theme.radiusMedium
            color: Theme.bgCard
            border.color: Theme.borderDim
            border.width: 1

            ColumnLayout {
                id: infoCol
                anchors.fill: parent
                anchors.margins: Math.round(10 * Theme.scaleFactor)
                spacing: 6

                RowLayout {
                    Layout.fillWidth: true
                    spacing: 8

                    Text {
                        text: root.currentConflict ? (root.currentConflict.font_name || root.currentConflict.filename) : ""
                        color: Theme.textPrimary
                        font.pixelSize: Theme.fontSizeMedium
                        font.bold: true
                        elide: Text.ElideRight
                        Layout.fillWidth: true
                    }

                    Rectangle {
                        readonly property bool isIdentical: Boolean(root.currentConflict && root.currentConflict.identical)
                        implicitWidth: statusBadgeTxt.implicitWidth + 12
                        implicitHeight: Math.round(20 * Theme.scaleFactor)
                        radius: Theme.radiusSmall
                        color: isIdentical ? "#2510b981" : "#25f59e0b"
                        border.color: isIdentical ? "#10b981" : "#f59e0b"
                        border.width: 1

                        Text {
                            id: statusBadgeTxt
                            anchors.centerIn: parent
                            text: parent.isIdentical ? "✔ Identical File" : "⚡ Different Version"
                            color: parent.isIdentical ? "#34d399" : "#fbbf24"
                            font.pixelSize: Math.round(8.5 * Theme.scaleFactor)
                            font.bold: true
                        }
                    }

                    Rectangle {
                        visible: Boolean(root.currentConflict && root.currentConflict.is_system_font)
                        implicitWidth: sysBadgeTxt.implicitWidth + 10
                        implicitHeight: Math.round(20 * Theme.scaleFactor)
                        radius: Theme.radiusSmall
                        color: "#2538bdf8"
                        border.color: "#38bdf8"
                        border.width: 1

                        Text {
                            id: sysBadgeTxt
                            anchors.centerIn: parent
                            text: "System Font"
                            color: "#7dd3fc"
                            font.pixelSize: Math.round(8.5 * Theme.scaleFactor)
                            font.bold: true
                        }
                    }
                }

                Rectangle { Layout.fillWidth: true; height: 1; color: Theme.borderDim }

                Text {
                    Layout.fillWidth: true
                    text: "New file: " + (root.currentConflict ? (root.currentConflict.filename + "  (" + root.currentConflict.src_size + ")") : "")
                    color: Theme.textSecondary
                    font.pixelSize: Theme.fontSizeSmall
                    elide: Text.ElideMiddle
                }

                Text {
                    Layout.fillWidth: true
                    text: "Existing: " + (root.currentConflict ? (root.currentConflict.existing_path + "  (" + root.currentConflict.existing_size + ")") : "")
                    color: Theme.textTertiary
                    font.family: "monospace"
                    font.pixelSize: Math.round(9 * Theme.scaleFactor)
                    elide: Text.ElideMiddle
                }

                Text {
                    Layout.fillWidth: true
                    visible: root.destDir !== ""
                    text: "Install folder: " + root.destDir
                    color: Theme.textTertiary
                    font.pixelSize: Math.round(9 * Theme.scaleFactor)
                    elide: Text.ElideMiddle
                }
            }
        }

        CheckBox {
            visible: root.remainingCount > 1
            checked: root.applyToAll
            onToggled: root.applyToAll = checked
            text: "Apply this choice to all remaining conflicts (" + root.remainingCount + ")"
            contentItem: Text {
                text: parent.text
                color: Theme.textSecondary
                font.pixelSize: Theme.fontSizeSmall
                leftPadding: parent.indicator.width + parent.spacing
                verticalAlignment: Text.AlignVCenter
            }
        }

        Flow {
            Layout.fillWidth: true
            spacing: Math.round(8 * Theme.scaleFactor)

            Button {
                text: "🔄 Replace"
                onClicked: root.applyChoice("replace")
                contentItem: Text {
                    text: parent.text
                    color: "#ffffff"
                    font.bold: true
                    font.pixelSize: Theme.fontSizeSmall
                    horizontalAlignment: Text.AlignHCenter
                }
                background: Rectangle {
                    implicitWidth: Math.round(108 * Theme.scaleFactor)
                    implicitHeight: Math.round(34 * Theme.scaleFactor)
                    color: parent.hovered ? Theme.accentHover : Theme.accent
                    radius: Theme.radiusMedium
                }
            }

            Button {
                text: "📑 Install Anyway (Keep Both)"
                onClicked: root.applyChoice("keep_both")
                contentItem: Text {
                    text: parent.text
                    color: Theme.textPrimary
                    font.bold: true
                    font.pixelSize: Theme.fontSizeSmall
                    horizontalAlignment: Text.AlignHCenter
                }
                background: Rectangle {
                    implicitWidth: Math.round(190 * Theme.scaleFactor)
                    implicitHeight: Math.round(34 * Theme.scaleFactor)
                    color: parent.hovered ? Theme.bgHover : Theme.bgCard
                    border.color: Theme.accent
                    border.width: 1
                    radius: Theme.radiusMedium
                }
            }

            Button {
                text: "⏭️ Skip"
                onClicked: root.applyChoice("skip")
                contentItem: Text {
                    text: parent.text
                    color: Theme.textPrimary
                    font.pixelSize: Theme.fontSizeSmall
                    horizontalAlignment: Text.AlignHCenter
                }
                background: Rectangle {
                    implicitWidth: Math.round(78 * Theme.scaleFactor)
                    implicitHeight: Math.round(34 * Theme.scaleFactor)
                    color: parent.hovered ? Theme.bgHover : Theme.bgCard
                    border.color: Theme.borderDim
                    radius: Theme.radiusMedium
                }
            }

            Button {
                text: "Cancel All"
                onClicked: root.close()
                contentItem: Text {
                    text: parent.text
                    color: Theme.textDanger
                    font.pixelSize: Theme.fontSizeSmall
                    horizontalAlignment: Text.AlignHCenter
                }
                background: Rectangle {
                    implicitWidth: Math.round(88 * Theme.scaleFactor)
                    implicitHeight: Math.round(34 * Theme.scaleFactor)
                    color: parent.hovered ? "#25f87171" : "transparent"
                    border.color: Theme.borderDim
                    radius: Theme.radiusMedium
                }
            }
        }
    }
}

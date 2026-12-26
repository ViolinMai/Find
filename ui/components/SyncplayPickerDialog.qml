import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import ".."

Dialog {
    id: root
    title: "Watch in Syncplay"
    modal: true
    anchors.centerIn: Overlay.overlay
    width: Math.min(Math.round(580 * sc), Overlay.overlay ? Overlay.overlay.width - 28 : 620)
    height: Math.min(Math.round(500 * sc), Overlay.overlay ? Overlay.overlay.height - 28 : 540)
    padding: Math.round(14 * sc)
    closePolicy: Popup.CloseOnEscape | Popup.CloseOnPressOutside

    property bool useMediaHubTheme: false
    readonly property real sc: useMediaHubTheme ? Theme.mhScaleFactor : Theme.scaleFactor
    readonly property color accentCol: useMediaHubTheme ? Theme.mhAccent : Theme.accent
    readonly property color surfaceCol: useMediaHubTheme ? Theme.mhBgBase : Theme.bgSurface
    readonly property color cardCol: useMediaHubTheme ? Theme.mhBgCard : Theme.bgCard

    property string workPath: ""
    property string workTitle: ""
    property var episodesList: []
    property var syncStatus: ({ available: false, host: "", port: "", room: "", name: "", configured: false })
    // -1 = Auto HDR, 1 = Force HDR ON, 0 = Force SDR
    property int hdrMode: -1
    property string selectedEpisodePath: ""

    function openForWork(pathStr, titleStr) {
        if (!backend || !pathStr) return
        workPath = pathStr
        workTitle = titleStr || ""
        syncFilterInput.text = ""
        hdrMode = -1
        syncStatus = backend.getSyncplayStatus()
        var eps = backend.getSyncplayEpisodesForWork(pathStr)
        episodesList = eps || []

        if (episodesList.length === 0) {
            backend.launchInSyncplay(pathStr, -1)
            return
        }
        if (episodesList.length === 1) {
            backend.launchInSyncplay(episodesList[0].path, -1)
            return
        }

        // Pre-select resume/next-up episode
        var targetIdx = 0
        selectedEpisodePath = episodesList[0].path
        for (var i = 0; i < episodesList.length; i++) {
            if (episodesList[i].is_resume_target) {
                targetIdx = i
                selectedEpisodePath = episodesList[i].path
                break
            }
        }
        root.open()
        syncFilterInput.forceActiveFocus()
        Qt.callLater(function() {
            if (epPickerList.count > targetIdx) {
                epPickerList.positionViewAtIndex(targetIdx, ListView.Center)
            }
        })
    }

    function launchPath(epPath) {
        if (!backend || !epPath) return
        root.close()
        backend.launchInSyncplay(epPath, root.hdrMode)
    }

    background: Rectangle {
        color: root.surfaceCol
        border.color: root.accentCol
        border.width: 1
        radius: Theme.radiusLarge
    }

    header: Rectangle {
        implicitHeight: Math.round(48 * root.sc)
        height: implicitHeight
        color: root.cardCol
        radius: Theme.radiusLarge

        RowLayout {
            anchors.fill: parent
            anchors.leftMargin: 16
            anchors.rightMargin: 16
            spacing: 10

            Text {
                text: "🔄 Syncplay — " + (root.workTitle !== "" ? root.workTitle : "Choose Episode")
                color: Theme.textPrimary
                font.pixelSize: Math.round(13.5 * root.sc)
                font.bold: true
                elide: Text.ElideRight
                Layout.fillWidth: true
            }

            Rectangle {
                visible: Boolean(root.syncStatus && root.syncStatus.configured)
                implicitWidth: srvPillTxt.implicitWidth + 14
                implicitHeight: Math.round(22 * root.sc)
                radius: height / 2
                color: Qt.rgba(root.accentCol.r, root.accentCol.g, root.accentCol.b, 0.2)
                border.color: root.accentCol
                border.width: 1

                Text {
                    id: srvPillTxt
                    anchors.centerIn: parent
                    text: (root.syncStatus.name || "") + " • " + (root.syncStatus.room || "") + " @ " + (root.syncStatus.host || "")
                    color: Theme.textPrimary
                    font.pixelSize: Math.round(9 * root.sc)
                    font.bold: true
                    elide: Text.ElideRight
                }
            }
        }
    }

    contentItem: ColumnLayout {
        spacing: Math.round(10 * root.sc)

        Rectangle {
            visible: Boolean(root.syncStatus && !root.syncStatus.available)
            Layout.fillWidth: true
            implicitHeight: warnTxt.implicitHeight + 12
            radius: Theme.radiusSmall
            color: "#30f87171"
            border.color: "#f87171"
            Text {
                id: warnTxt
                anchors.centerIn: parent
                text: "⚠️ Syncplay executable not found in PATH."
                color: "#fca5a5"
                font.pixelSize: Math.round(10.5 * root.sc)
                font.bold: true
            }
        }

        // Filter & HDR Mode Controls
        RowLayout {
            Layout.fillWidth: true
            spacing: 8

            TextField {
                id: syncFilterInput
                Layout.fillWidth: true
                placeholderText: "🔍 Filter episodes..."
                color: Theme.textPrimary
                font.pixelSize: Math.round(11 * root.sc)
                selectByMouse: true
                background: Rectangle {
                    implicitHeight: Math.round(32 * root.sc)
                    color: root.cardCol
                    radius: Theme.radiusSmall
                    border.color: syncFilterInput.activeFocus ? root.accentCol : Theme.borderDim
                }
            }

            RowLayout {
                spacing: 4
                Repeater {
                    model: [
                        { val: -1, lbl: "Auto HDR" },
                        { val: 1, lbl: "HDR ON" },
                        { val: 0, lbl: "SDR" }
                    ]
                    delegate: Rectangle {
                        readonly property bool isChosen: root.hdrMode === modelData.val
                        implicitWidth: hLbl.implicitWidth + Math.round(14 * root.sc)
                        height: Math.round(30 * root.sc)
                        radius: Theme.radiusSmall
                        color: isChosen ? (modelData.val === 1 ? "#d97706" : root.accentCol) : root.cardCol
                        border.color: isChosen ? "#ffffff" : Theme.borderDim
                        border.width: 1

                        Text {
                            id: hLbl
                            anchors.centerIn: parent
                            text: modelData.lbl
                            color: parent.isChosen ? "#ffffff" : Theme.textSecondary
                            font.pixelSize: Math.round(9.5 * root.sc)
                            font.bold: parent.isChosen
                        }
                        MouseArea {
                            anchors.fill: parent
                            cursorShape: Qt.PointingHandCursor
                            onClicked: root.hdrMode = modelData.val
                        }
                    }
                }
            }
        }

        // Episodes List
        Rectangle {
            Layout.fillWidth: true
            Layout.fillHeight: true
            color: "#1a000000"
            radius: Theme.radiusMedium
            border.color: Theme.borderDim
            clip: true

            ListView {
                id: epPickerList
                anchors.fill: parent
                anchors.margins: 6
                spacing: 4
                clip: true

                model: {
                    var q = syncFilterInput.text.trim().toLowerCase()
                    var all = root.episodesList || []
                    if (q === "") return all
                    var out = []
                    for (var i = 0; i < all.length; i++) {
                        var item = all[i]
                        if (String(item.name || "").toLowerCase().indexOf(q) !== -1
                            || String(item.title || "").toLowerCase().indexOf(q) !== -1
                            || String(item.ep_num || "").toLowerCase().indexOf(q) !== -1) {
                            out.push(item)
                        }
                    }
                    return out
                }

                ScrollBar.vertical: ScrollBar { policy: ScrollBar.AsNeeded }

                delegate: Rectangle {
                    readonly property bool isSel: root.selectedEpisodePath === modelData.path
                    width: ListView.view.width - 6
                    height: Math.round(46 * root.sc)
                    radius: Theme.radiusSmall
                    color: isSel
                           ? Qt.rgba(root.accentCol.r, root.accentCol.g, root.accentCol.b, 0.28)
                           : (epPickMouse.containsMouse ? Theme.bgHover : root.cardCol)
                    border.color: isSel ? root.accentCol : (modelData.is_resume_target ? Qt.rgba(root.accentCol.r, root.accentCol.g, root.accentCol.b, 0.55) : Theme.borderDim)
                    border.width: isSel ? 1.5 : 1

                    RowLayout {
                        anchors.fill: parent
                        anchors.leftMargin: 10
                        anchors.rightMargin: 10
                        spacing: 8

                        Rectangle {
                            Layout.preferredWidth: Math.max(Math.round(34 * root.sc), epNumLbl.implicitWidth + 10)
                            Layout.preferredHeight: Math.round(24 * root.sc)
                            radius: Theme.radiusSmall
                            color: Qt.rgba(root.accentCol.r, root.accentCol.g, root.accentCol.b, modelData.is_watched ? 0.12 : 0.24)
                            border.color: root.accentCol
                            border.width: 1

                            Text {
                                id: epNumLbl
                                anchors.centerIn: parent
                                text: modelData.ep_num || ""
                                color: modelData.is_watched ? Theme.textSecondary : "#ffffff"
                                font.pixelSize: Math.round(10 * root.sc)
                                font.bold: true
                            }
                        }

                        ColumnLayout {
                            Layout.fillWidth: true
                            spacing: 1

                            RowLayout {
                                Layout.fillWidth: true
                                spacing: 6

                                Text {
                                    Layout.fillWidth: true
                                    text: (modelData.title && modelData.title !== "") ? modelData.title : modelData.name
                                    color: modelData.is_watched ? Theme.textSecondary : Theme.textPrimary
                                    font.pixelSize: Math.round(11 * root.sc)
                                    font.bold: true
                                    elide: Text.ElideRight
                                }

                                Rectangle {
                                    visible: Boolean(modelData.is_resume_target)
                                    implicitWidth: nextBadgeTxt.implicitWidth + 10
                                    implicitHeight: Math.round(16 * root.sc)
                                    radius: Math.round(4 * root.sc)
                                    color: Qt.rgba(root.accentCol.r, root.accentCol.g, root.accentCol.b, 0.26)
                                    border.color: root.accentCol
                                    Text {
                                        id: nextBadgeTxt
                                        anchors.centerIn: parent
                                        text: "NEXT / RESUME"
                                        color: "#ffffff"
                                        font.pixelSize: Math.round(7.5 * root.sc)
                                        font.bold: true
                                    }
                                }

                                Rectangle {
                                    visible: Boolean(modelData.is_hdr)
                                    implicitWidth: hdrBadgeTxt.implicitWidth + 8
                                    implicitHeight: Math.round(16 * root.sc)
                                    radius: Math.round(4 * root.sc)
                                    color: "#30fbbf24"
                                    border.color: "#fbbf24"
                                    Text {
                                        id: hdrBadgeTxt
                                        anchors.centerIn: parent
                                        text: "HDR"
                                        color: "#fde68a"
                                        font.pixelSize: Math.round(7.5 * root.sc)
                                        font.bold: true
                                    }
                                }

                                Text {
                                    visible: Boolean(modelData.is_watched)
                                    text: "✓"
                                    color: root.accentCol
                                    font.bold: true
                                    font.pixelSize: Math.round(11 * root.sc)
                                }
                            }

                            Text {
                                Layout.fillWidth: true
                                text: (modelData.season_label ? (modelData.season_label + " • ") : "") + modelData.name
                                color: Theme.textTertiary
                                font.pixelSize: Math.round(8.5 * root.sc)
                                elide: Text.ElideMiddle
                            }
                        }
                    }

                    MouseArea {
                        id: epPickMouse
                        anchors.fill: parent
                        hoverEnabled: true
                        cursorShape: Qt.PointingHandCursor
                        onClicked: {
                            root.selectedEpisodePath = modelData.path
                        }
                        onDoubleClicked: {
                            root.launchPath(modelData.path)
                        }
                    }
                }
            }
        }

        RowLayout {
            Layout.fillWidth: true
            spacing: 8

            Text {
                Layout.fillWidth: true
                text: "Double-click an episode or select and press Launch"
                color: Theme.textTertiary
                font.pixelSize: Math.round(9.5 * root.sc)
                elide: Text.ElideRight
            }

            Button {
                text: "Cancel"
                onClicked: root.close()
                contentItem: Text {
                    text: parent.text
                    color: Theme.textSecondary
                    font.pixelSize: Math.round(10.5 * root.sc)
                    horizontalAlignment: Text.AlignHCenter
                }
                background: Rectangle {
                    implicitWidth: Math.round(80 * root.sc)
                    implicitHeight: Math.round(32 * root.sc)
                    color: parent.hovered ? Theme.bgHover : "transparent"
                    border.color: Theme.borderDim
                    radius: Theme.radiusSmall
                }
            }

            Button {
                text: "🔄 Launch Syncplay"
                enabled: root.selectedEpisodePath !== "" && Boolean(root.syncStatus && root.syncStatus.available)
                onClicked: root.launchPath(root.selectedEpisodePath)
                contentItem: Text {
                    text: parent.text
                    color: parent.enabled ? "#ffffff" : Theme.textTertiary
                    font.bold: true
                    font.pixelSize: Math.round(10.5 * root.sc)
                    horizontalAlignment: Text.AlignHCenter
                }
                background: Rectangle {
                    implicitWidth: Math.round(145 * root.sc)
                    implicitHeight: Math.round(32 * root.sc)
                    color: parent.enabled ? (parent.hovered ? Qt.lighter(root.accentCol, 1.15) : root.accentCol) : root.cardCol
                    radius: Theme.radiusSmall
                }
            }
        }
    }
}

import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import QtQuick.Effects
import ".."

Rectangle {
    id: root
    color: Theme.bgSidebar

    readonly property var item: backend ? backend.selectedItem : null
    readonly property bool hasSelection: item && item.path !== undefined && item.path !== ""

    function safeVal(val) {
        return (val !== undefined && val !== null) ? String(val) : ""
    }

    ColumnLayout {
        anchors.fill: parent
        anchors.margins: 12
        spacing: 10

        Text {
            text: "Details & Preview"
            color: Theme.textTertiary
            font.pixelSize: Theme.fontSizeSmall
            font.bold: true
        }

        // Preview Viewport (Adapts to aspect ratio & shows tall vertical poster for movies, series & manga!)
        Item {
            readonly property bool isMangaItem: root.hasSelection && root.item.is_manga === true
            readonly property bool isMangaWork: root.hasSelection && root.item.is_manga_work === true
            readonly property bool hasPosterImg: root.hasSelection && root.safeVal(root.item.poster) !== "" && (!root.item.is_dir || isMangaWork || (backend && backend.showSeriesPosters))
            readonly property bool hasMangaThumb: isMangaItem && root.safeVal(root.item.thumb) !== ""
            readonly property bool isPortraitPreview: hasPosterImg || isMangaItem
            Layout.fillWidth: true
            Layout.preferredHeight: Math.min(
                Math.round((isPortraitPreview ? 255 : 180) * Theme.scaleFactor),
                Math.max(110, root.height * (isPortraitPreview ? 0.46 : 0.36))
            )

            // Folder Preview inside Details Panel (when no vertical poster overrides it)
            FolderPreviewIcon {
                visible: root.hasSelection && root.item.is_dir === true && !parent.hasPosterImg
                width: Math.min(parent.width * 0.78, parent.height * 0.94)
                height: width * 0.88
                anchors.centerIn: parent
                previews: (root.hasSelection && root.item.folder_previews) ? root.item.folder_previews : []
            }

            // Image, Video, Manga Cover, or Vertical Poster Preview (With Rounded Corners Mask Matching Exact Painted Bounds)
            Item {
                visible: root.hasSelection && (parent.hasPosterImg || parent.hasMangaThumb || root.item.is_image === true || (root.item.is_video === true && root.safeVal(root.item.thumb) !== ""))
                anchors.fill: parent

                Image {
                    id: panelImg
                    anchors.centerIn: parent
                    width: parent.width
                    height: parent.height
                    visible: false
                    source: parent.visible
                            ? (parent.parent.hasPosterImg
                               ? ("file://" + root.safeVal(root.item.poster))
                               : (root.item.is_image ? "file://" + root.safeVal(root.item.path) : "file://" + root.safeVal(root.item.thumb)))
                            : ""
                    fillMode: Image.PreserveAspectFit
                    asynchronous: true
                    cache: true
                    smooth: true
                    mipmap: true
                }

                Item {
                    id: paintedImgBox
                    anchors.centerIn: parent
                    width: panelImg.paintedWidth > 0 ? Math.round(panelImg.paintedWidth) : 0
                    height: panelImg.paintedHeight > 0 ? Math.round(panelImg.paintedHeight) : 0
                    visible: panelImg.status === Image.Ready && width > 0 && height > 0

                    Rectangle {
                        id: panelImgMask
                        anchors.fill: parent
                        radius: Math.round(9 * Theme.scaleFactor)
                        visible: false
                        layer.enabled: true
                        layer.smooth: true
                    }

                    Image {
                        anchors.fill: parent
                        source: panelImg.source
                        fillMode: Image.Stretch
                        asynchronous: true
                        cache: true
                        smooth: true
                        mipmap: true
                        layer.enabled: paintedImgBox.visible
                        layer.smooth: true
                        layer.effect: MultiEffect {
                            maskEnabled: true
                            maskSource: panelImgMask
                        }
                    }

                    Rectangle {
                        anchors.fill: parent
                        radius: Math.round(9 * Theme.scaleFactor)
                        color: "transparent"
                        border.color: parent.parent.parent.hasPosterImg ? "transparent" : Theme.borderDim
                        border.width: parent.parent.parent.hasPosterImg ? 0 : 1
                    }
                }
            }

            // Text / Code Preview Box
            Rectangle {
                anchors.fill: parent
                visible: root.hasSelection && root.safeVal(root.item.preview_text) !== "" && !root.item.is_image && !root.item.is_video && !root.item.is_dir
                color: Theme.bgSurface
                radius: Theme.radiusMedium
                border.color: Theme.borderDim
                border.width: 1
                clip: true

                ScrollView {
                    anchors.fill: parent
                    anchors.margins: 8
                    clip: true

                    Text {
                        width: parent.width
                        text: root.hasSelection ? root.safeVal(root.item.preview_text) : ""
                        color: Theme.textSecondary
                        font.family: "monospace"
                        font.pixelSize: Theme.fontSizeSmall
                        wrapMode: Text.WrapAnywhere
                    }
                }
            }

            // Crisp Vector Icon or Empty / No Selection Fallback
            Rectangle {
                anchors.fill: parent
                visible: !root.hasSelection || (!root.item.is_dir && !root.item.is_image && !parent.hasMangaThumb && (!root.item.is_video || root.safeVal(root.item.thumb) === "") && root.safeVal(root.item.preview_text) === "" && !parent.isMangaItem)
                color: Theme.bgSurface
                radius: Theme.radiusMedium
                border.color: Theme.borderDim
                border.width: 1

                readonly property string itemIconVal: root.hasSelection ? root.safeVal(root.item.icon) : ""
                readonly property bool hasCustomFileIcon: itemIconVal.indexOf("/") !== -1 || itemIconVal.indexOf(".") !== -1

                ColumnLayout {
                    anchors.centerIn: parent
                    width: parent.width - 16
                    spacing: 8

                    Image {
                        visible: parent.parent.hasCustomFileIcon
                        Layout.alignment: Qt.AlignHCenter
                        Layout.preferredWidth: Math.round(68 * Theme.scaleFactor)
                        Layout.preferredHeight: Math.round(68 * Theme.scaleFactor)
                        source: visible ? ("file://" + parent.parent.itemIconVal) : ""
                        fillMode: Image.PreserveAspectFit
                        sourceSize.width: Math.round(width * Screen.devicePixelRatio * 2.0)
                        sourceSize.height: Math.round(height * Screen.devicePixelRatio * 2.0)
                        smooth: true
                        mipmap: true
                    }

                    Text {
                        Layout.fillWidth: true
                        horizontalAlignment: Text.AlignHCenter
                        wrapMode: Text.WordWrap
                        text: root.hasSelection ? (parent.parent.hasCustomFileIcon ? root.safeVal(root.item.type) : "📄 No preview available") : "📂 Select an item to inspect"
                        color: Theme.textTertiary
                        font.pixelSize: Theme.fontSizeNormal
                        font.bold: parent.parent.hasCustomFileIcon
                    }
                }
            }

            // Loading Cover placeholder for Manga files while fast thumbnail renders
            Rectangle {
                anchors.fill: parent
                visible: parent.isMangaItem && !parent.hasMangaThumb
                color: Theme.bgSurface
                radius: Theme.radiusMedium
                border.color: Theme.borderDim
                border.width: 1

                Text {
                    anchors.centerIn: parent
                    text: "📖 Loading cover…"
                    color: Theme.textTertiary
                    font.pixelSize: Theme.fontSizeNormal
                }
            }
        }

        // Details Metadata Section
        Flickable {
            id: detailsFlick
            Layout.fillWidth: true
            Layout.fillHeight: true
            contentWidth: width
            contentHeight: detailsCol.implicitHeight + 12
            clip: true
            boundsBehavior: Flickable.StopAtBounds

            ScrollBar.vertical: ScrollBar {
                policy: ScrollBar.AsNeeded
            }
            SmoothScroll { target: detailsFlick; orientation: Qt.Vertical }

            ColumnLayout {
                id: detailsCol
                width: detailsFlick.width
                spacing: 7

                Text {
                    Layout.fillWidth: true
                    text: {
                        if (!root.hasSelection) return "Current Location"
                        var epT = root.safeVal(root.item.episode_title)
                        return epT !== "" ? epT : root.safeVal(root.item.name)
                    }
                    color: Theme.textPrimary
                    font.pixelSize: Theme.fontSizeTitle
                    font.bold: true
                    horizontalAlignment: Text.AlignLeft
                    wrapMode: Text.WrapAnywhere
                    maximumLineCount: 2
                    elide: Text.ElideRight
                }

                Rectangle {
                    Layout.fillWidth: true
                    implicitHeight: 1
                    color: Theme.borderDim
                }

                component DetailRow: RowLayout {
                    property string label: ""
                    property string val: ""
                    visible: val !== ""
                    Layout.fillWidth: true
                    spacing: 6

                    Text {
                        Layout.preferredWidth: Math.min(85, root.width * 0.35)
                        text: parent.label
                        color: Theme.textTertiary
                        font.pixelSize: Theme.fontSizeSmall
                        elide: Text.ElideRight
                    }
                    Text {
                        Layout.fillWidth: true
                        text: parent.val
                        color: Theme.textSecondary
                        font.pixelSize: Theme.fontSizeSmall
                        horizontalAlignment: Text.AlignLeft
                        elide: Text.ElideMiddle
                    }
                }

                readonly property bool isVideoItem: root.hasSelection && root.item.is_video === true
                readonly property bool isImageItem: root.hasSelection && root.item.is_image === true
                readonly property bool isMangaChapter: root.hasSelection && root.item.is_manga === true
                readonly property bool isMangaWorkItem: root.hasSelection && root.item.is_manga_work === true

                // Manga Reading Status Pill + Progress Bar
                ColumnLayout {
                    visible: detailsCol.isMangaChapter || detailsCol.isMangaWorkItem
                    Layout.fillWidth: true
                    spacing: 6

                    RowLayout {
                        Layout.fillWidth: true
                        spacing: 6

                        Rectangle {
                            readonly property bool isDone: Boolean(root.hasSelection && root.item.is_watched === true)
                            readonly property real progVal: root.hasSelection ? Number(root.item.progress || 0) : 0
                            implicitWidth: mangaStatusTxt.implicitWidth + 14
                            implicitHeight: Math.round(20 * Theme.scaleFactor)
                            radius: Math.round(10 * Theme.scaleFactor)
                            color: isDone ? "#2610b981" : (progVal > 0 ? "#240a84ff" : Theme.bgSurface)
                            border.color: isDone ? "#10b981" : (progVal > 0 ? "#0a84ff" : Theme.borderDim)
                            border.width: 1

                            Text {
                                id: mangaStatusTxt
                                anchors.centerIn: parent
                                text: root.hasSelection ? ((parent.isDone ? "✓ " : "") + root.safeVal(root.item.manga_status)) : ""
                                color: parent.isDone ? "#34d399" : (parent.progVal > 0 ? "#60a5fa" : Theme.textSecondary)
                                font.pixelSize: Math.round(10 * Theme.scaleFactor)
                                font.bold: true
                            }
                        }

                        Item { Layout.fillWidth: true }
                    }

                    Rectangle {
                        Layout.fillWidth: true
                        implicitHeight: Math.max(4, Math.round(4 * Theme.scaleFactor))
                        radius: implicitHeight / 2
                        color: "#22ffffff"
                        clip: true

                        Rectangle {
                            width: parent.width * Math.min(1.0, Math.max(0.0, root.hasSelection ? (root.item.is_watched ? 1.0 : Number(root.item.progress || 0)) : 0))
                            height: parent.height
                            radius: parent.radius
                            color: (root.hasSelection && root.item.is_watched) ? "#10b981" : "#0a84ff"
                        }
                    }
                }

                // Manga Action Button
                Rectangle {
                    visible: detailsCol.isMangaChapter || detailsCol.isMangaWorkItem
                    Layout.fillWidth: true
                    implicitHeight: Math.round(32 * Theme.scaleFactor)
                    radius: Theme.radiusMedium
                    color: mangaOpenMouse.containsMouse ? "#2591ff" : "#0a84ff"

                    Text {
                        anchors.centerIn: parent
                        text: detailsCol.isMangaWorkItem ? "📖 Resume Reading" : "📖 Read in AetherView"
                        color: "#ffffff"
                        font.pixelSize: Theme.fontSizeSmall
                        font.bold: true
                    }

                    MouseArea {
                        id: mangaOpenMouse
                        anchors.fill: parent
                        hoverEnabled: true
                        cursorShape: Qt.PointingHandCursor
                        onClicked: {
                            if (!backend || !root.hasSelection) return
                            if (detailsCol.isMangaWorkItem) {
                                backend.resumeMediaFolder(root.safeVal(root.item.path))
                            } else {
                                backend.openInAetherView(root.safeVal(root.item.path))
                            }
                        }
                    }
                }

                DetailRow { visible: detailsCol.isMangaChapter || detailsCol.isMangaWorkItem; label: "Series"; val: root.hasSelection ? root.safeVal(root.item.manga_series) : "" }
                DetailRow { visible: detailsCol.isMangaChapter; label: "Chapter"; val: root.hasSelection ? root.safeVal(root.item.manga_chapter) : "" }
                DetailRow { visible: detailsCol.isMangaChapter; label: "Pages"; val: root.hasSelection ? root.safeVal(root.item.manga_pages) : "" }
                DetailRow { visible: detailsCol.isMangaChapter; label: "Format"; val: root.hasSelection ? root.safeVal(root.item.manga_format) : "" }
                DetailRow { visible: detailsCol.isMangaChapter; label: "File"; val: root.hasSelection ? root.safeVal(root.item.name) : "" }
                DetailRow { visible: detailsCol.isMangaWorkItem; label: "Chapters"; val: root.hasSelection ? root.safeVal(root.item.manga_chapters_str) : "" }
                DetailRow { visible: detailsCol.isMangaWorkItem; label: "Next Up"; val: root.hasSelection ? root.safeVal(root.item.manga_resume_str) : "" }

                DetailRow { label: "Selected"; val: (root.hasSelection && root.item.is_multi === true) ? (String(root.item.multi_count) + " Items") : "" }
                DetailRow { visible: !detailsCol.isMangaChapter && !detailsCol.isMangaWorkItem; label: "Episode"; val: root.hasSelection ? root.safeVal(root.item.episode_title) : "" }
                DetailRow { label: "Rating"; val: (root.hasSelection && root.safeVal(root.item.rating) !== "") ? ("⭐ " + root.safeVal(root.item.rating)) : "" }
                DetailRow { visible: !detailsCol.isMangaChapter; label: "Type"; val: root.hasSelection ? root.safeVal(root.item.type) : "Directory" }
                DetailRow { label: (root.hasSelection && root.item.is_multi === true) ? "Total Size" : "Size"; val: root.hasSelection ? root.safeVal(root.item.size) : "" }
                DetailRow { label: "Modified"; val: root.hasSelection ? root.safeVal(root.item.modified) : "" }

                DetailRow { visible: detailsCol.isImageItem; label: "Resolution"; val: root.hasSelection ? (root.safeVal(root.item.resolution) || "…") : "" }
                DetailRow { visible: detailsCol.isImageItem; label: "Format / Codec"; val: root.hasSelection ? (root.safeVal(root.item.codec) || "…") : "" }
                DetailRow { visible: detailsCol.isImageItem; label: "Color Mode"; val: root.hasSelection ? (root.safeVal(root.item.color_profile) || "…") : "" }
                DetailRow { visible: detailsCol.isImageItem; label: "Compression"; val: root.hasSelection ? (root.safeVal(root.item.compression) || "…") : "" }

                DetailRow { visible: detailsCol.isVideoItem; label: "Resolution"; val: root.hasSelection ? (root.safeVal(root.item.resolution) || "…") : "" }
                DetailRow { visible: detailsCol.isVideoItem; label: "Video Codec"; val: root.hasSelection ? (root.safeVal(root.item.codec) || "…") : "" }
                DetailRow { visible: detailsCol.isVideoItem; label: "Bit Depth"; val: root.hasSelection ? (root.safeVal(root.item.bit_depth) || "…") : "" }
                DetailRow { visible: detailsCol.isVideoItem; label: "Color Space"; val: root.hasSelection ? (root.safeVal(root.item.color_profile) || "…") : "" }
                DetailRow { visible: detailsCol.isVideoItem; label: "Framerate"; val: root.hasSelection ? (root.safeVal(root.item.fps) || "…") : "" }
                DetailRow { visible: detailsCol.isVideoItem; label: "Bitrate"; val: root.hasSelection ? (root.safeVal(root.item.bitrate) || "…") : "" }
                DetailRow { visible: detailsCol.isVideoItem; label: "Audio Codec"; val: root.hasSelection ? (root.safeVal(root.item.audio_codec) || "…") : "" }

                // Audio Languages Row (Arabic always first when present)
                RowLayout {
                    visible: detailsCol.isVideoItem
                    Layout.fillWidth: true
                    spacing: 6

                    Text {
                        Layout.preferredWidth: Math.min(85, root.width * 0.35)
                        Layout.alignment: Qt.AlignTop
                        text: "Audio Langs"
                        color: Theme.textTertiary
                        font.pixelSize: Theme.fontSizeSmall
                        elide: Text.ElideRight
                    }

                    Flow {
                        Layout.fillWidth: true
                        spacing: 4

                        Repeater {
                            model: (root.hasSelection && root.item.audio_langs && root.item.audio_langs.length > 0) ? root.item.audio_langs : ["…"]
                            delegate: Rectangle {
                                readonly property bool isAr: String(modelData).toLowerCase().startsWith("ar")
                                implicitWidth: aLangTxt.implicitWidth + 10
                                implicitHeight: Math.round(18 * Theme.scaleFactor)
                                radius: Theme.radiusSmall
                                color: isAr ? "#2810b981" : Theme.bgSurface
                                border.color: isAr ? "#10b981" : Theme.borderDim
                                border.width: 1

                                Text {
                                    id: aLangTxt
                                    anchors.centerIn: parent
                                    text: String(modelData)
                                    color: parent.isAr ? "#34d399" : Theme.textSecondary
                                    font.pixelSize: Math.round(9 * Theme.scaleFactor)
                                    font.bold: parent.isAr
                                }
                            }
                        }
                    }
                }

                // Subtitle Languages Row (Internal + External, Arabic always first when present)
                RowLayout {
                    visible: detailsCol.isVideoItem
                    Layout.fillWidth: true
                    spacing: 6

                    Text {
                        Layout.preferredWidth: Math.min(85, root.width * 0.35)
                        Layout.alignment: Qt.AlignTop
                        text: "Subtitles"
                        color: Theme.textTertiary
                        font.pixelSize: Theme.fontSizeSmall
                        elide: Text.ElideRight
                    }

                    Flow {
                        Layout.fillWidth: true
                        spacing: 4

                        Repeater {
                            model: (root.hasSelection && root.item.sub_langs && root.item.sub_langs.length > 0) ? root.item.sub_langs : (root.hasSelection && root.safeVal(root.item.resolution) === "…" ? ["…"] : ["none"])
                            delegate: Rectangle {
                                readonly property string codeStr: String(modelData)
                                readonly property bool isAr: codeStr.toLowerCase().startsWith("ar")
                                readonly property bool isExt: codeStr.indexOf("ext") !== -1
                                implicitWidth: sLangTxt.implicitWidth + 10
                                implicitHeight: Math.round(18 * Theme.scaleFactor)
                                radius: Theme.radiusSmall
                                color: isAr ? "#2810b981" : (isExt ? "#250078d4" : Theme.bgSurface)
                                border.color: isAr ? "#10b981" : (isExt ? Theme.accent : Theme.borderDim)
                                border.width: 1

                                Text {
                                    id: sLangTxt
                                    anchors.centerIn: parent
                                    text: parent.codeStr
                                    color: parent.isAr ? "#34d399" : (parent.isExt ? "#38bdf8" : Theme.textSecondary)
                                    font.pixelSize: Math.round(9 * Theme.scaleFactor)
                                    font.bold: parent.isAr || parent.isExt
                                }
                            }
                        }
                    }
                }

                // Jellyfin Synopsis / Overview Box
                Rectangle {
                    visible: root.hasSelection && root.safeVal(root.item.overview) !== ""
                    Layout.fillWidth: true
                    implicitHeight: overviewCol.implicitHeight + 14
                    radius: Theme.radiusSmall
                    color: Theme.bgSurface
                    border.color: Theme.borderDim
                    border.width: 1

                    ColumnLayout {
                        id: overviewCol
                        anchors.fill: parent
                        anchors.margins: 8
                        spacing: 4

                        Text {
                            text: "📖 Synopsis (Jellyfin)"
                            color: Theme.accent
                            font.pixelSize: Theme.fontSizeSmall
                            font.bold: true
                        }
                        Text {
                            Layout.fillWidth: true
                            text: root.hasSelection ? root.safeVal(root.item.overview) : ""
                            color: Theme.textSecondary
                            font.pixelSize: Theme.fontSizeSmall
                            wrapMode: Text.WordWrap
                        }
                    }
                }

                // Clickable Path Row -> Copies plaintext path directly on click!
                Rectangle {
                    Layout.fillWidth: true
                    implicitHeight: pathRowLayout.implicitHeight + 10
                    radius: Theme.radiusSmall
                    color: pathCopyMouse.containsMouse ? Theme.bgHover : Theme.bgSurface
                    border.color: pathCopyMouse.containsMouse ? Theme.accent : Theme.borderDim
                    border.width: 1

                    RowLayout {
                        id: pathRowLayout
                        anchors.fill: parent
                        anchors.margins: 6
                        spacing: 6

                        Text {
                            text: "📋 Path"
                            color: pathCopyMouse.containsMouse ? Theme.accent : Theme.textTertiary
                            font.pixelSize: Theme.fontSizeSmall
                            font.bold: true
                        }
                        Text {
                            Layout.fillWidth: true
                            text: root.hasSelection ? root.safeVal(root.item.path) : (backend ? backend.currentPath : "")
                            color: Theme.textPrimary
                            font.pixelSize: Theme.fontSizeSmall
                            elide: Text.ElideMiddle
                        }
                    }

                    MouseArea {
                        id: pathCopyMouse
                        anchors.fill: parent
                        hoverEnabled: true
                        cursorShape: Qt.PointingHandCursor
                        onClicked: {
                            if (!backend) return
                            var p = root.hasSelection ? root.safeVal(root.item.path) : backend.currentPath
                            if (p !== "") backend.copyToClipboard(p)
                        }
                    }
                }
            }
        }
    }
}

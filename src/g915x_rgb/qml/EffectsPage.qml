pragma ComponentBehavior: Bound

import QtQuick
import QtQuick.Controls as QQC2
import QtQuick.Layouts
import org.kde.kirigami as Kirigami
import G915X

GridLayout {
    id: root
    required property var editor
    readonly property var layers: editor.profile.layers
    // The effect being edited: "ambient", "startup" or a layer, such as "layer0".
    property string wanted: "ambient"
    readonly property int layerIndex: wanted.startsWith("layer") ? Number(wanted.slice(5)) : -1
    // A layer can go away, such as with undo or another profile.
    readonly property string slot: layerIndex < layers.length ? wanted : "ambient"
    readonly property var current: slot.startsWith("layer") ? layers[layerIndex] : editor.profile[slot]
    readonly property bool isLayer: slot.startsWith("layer")
    readonly property bool isLive: editor.effects.find(effect => effect.id === current.name)?.live ?? false

    columns: width > Kirigami.Units.gridUnit * 36 ? 2 : 1
    columnSpacing: Kirigami.Units.largeSpacing
    rowSpacing: Kirigami.Units.largeSpacing

    Panel {
        title: qsTr("Effects")
        Layout.preferredWidth: 2
        Flow {
            Layout.fillWidth: true
            spacing: Kirigami.Units.smallSpacing
            Repeater {
                model: [{ slot: "ambient", text: qsTr("Background") }]
                    .concat(root.layers.map((_, i) => ({ slot: "layer" + i, text: qsTr("Layer %1").arg(i + 1) })))
                    .concat([{ slot: "startup", text: qsTr("Once at login") }])
                delegate: QQC2.Button {
                    required property var modelData
                    readonly property bool current: root.slot === modelData.slot
                    text: modelData.text
                    checkable: true
                    checked: current
                    onClicked: {
                        root.wanted = modelData.slot;
                        // Clicking toggles the button; keep it tied to what is edited.
                        checked = Qt.binding(() => current);
                    }
                }
            }
            QQC2.Button {
                objectName: "addLayer"
                flat: true
                icon.name: "list-add"
                text: qsTr("Add layer")
                enabled: root.layers.length < root.editor.maxLayers
                onClicked: {
                    root.editor.addLayer();
                    root.wanted = "layer" + (root.layers.length - 1);
                }
            }
        }
        QQC2.Label {
            Layout.fillWidth: true
            wrapMode: Text.Wrap
            color: Kirigami.Theme.disabledTextColor
            text: root.slot === "startup" ? qsTr("Plays for a few seconds when the lighting starts after you log in.")
                : root.isLayer ? qsTr("Drawn over the background and the layers before it.")
                : qsTr("Plays all the time, in place of the profile's colors.")
        }
        GridLayout {
            columns: 4
            Layout.fillWidth: true
            uniformCellWidths: true
            Repeater {
                model: (root.isLayer ? [] : [{ id: "", label: qsTr("None"), detail: qsTr("Show the profile's colors"), live: false }])
                    .concat(root.editor.effects.filter(effect => !effect.live || root.slot !== "startup"))
                delegate: QQC2.Button {
                    id: choice
                    required property var modelData
                    readonly property bool current: root.current.name === modelData.id
                    Layout.fillWidth: true
                    checkable: true
                    checked: current
                    Accessible.name: modelData.label
                    onClicked: {
                        root.editor.setEffect(root.slot, "name", choice.modelData.id);
                        // Clicking toggles the button; keep it tied to the profile.
                        choice.checked = Qt.binding(() => choice.current);
                    }
                    contentItem: ColumnLayout {
                        Thumbnail {
                            visible: choice.modelData.id !== ""
                            Layout.fillWidth: true
                            Layout.preferredHeight: Kirigami.Units.gridUnit * 2
                            look: root.current ? root.editor.effectLook(root.slot, choice.modelData.id) : ""
                            playing: choice.hovered || choice.current
                        }
                        QQC2.Label {
                            Layout.fillWidth: true
                            Layout.fillHeight: true
                            horizontalAlignment: Text.AlignHCenter
                            verticalAlignment: Text.AlignVCenter
                            text: choice.modelData.label
                            font.bold: choice.current
                            elide: Text.ElideRight
                        }
                    }
                    QQC2.ToolTip.text: modelData.detail
                    QQC2.ToolTip.visible: hovered
                    QQC2.ToolTip.delay: Kirigami.Units.toolTipDelay
                }
            }
        }
    }

    Panel {
        title: qsTr("Adjust")
        Layout.preferredWidth: 1
        actions: QQC2.Button {
            objectName: "removeLayer"
            visible: root.isLayer
            text: qsTr("Remove layer")
            icon.name: "edit-delete-remove"
            onClicked: root.editor.removeLayer(root.layerIndex)
        }
        Kirigami.FormLayout {
            Layout.fillWidth: true
            enabled: root.current.name !== ""
            QQC2.ComboBox {
                id: area
                objectName: "layerArea"
                Kirigami.FormData.label: qsTr("Keys:")
                visible: root.isLayer
                textRole: "text"
                valueRole: "value"
                model: {
                    const areas = [{ text: qsTr("All keys"), value: "all" }]
                        .concat(root.editor.profile.groups.map(group => ({ text: group.label, value: group.id })));
                    if (root.current.area === "chosen")
                        areas.push({ text: qsTr("%1 chosen keys").arg(root.current.count), value: "chosen" });
                    if (root.editor.selection.count > 0)
                        areas.push({ text: qsTr("Use the %1 selected keys").arg(root.editor.selection.count), value: "selected" });
                    return areas;
                }
                currentIndex: model.findIndex(option => option.value === root.current.area)
                onActivated: if (currentValue !== "chosen") root.editor.setLayerArea(root.layerIndex, currentValue)
                QQC2.ToolTip.text: qsTr("To choose keys one by one, select them on the Colors tab first.")
                QQC2.ToolTip.visible: hovered
                QQC2.ToolTip.delay: Kirigami.Units.toolTipDelay
            }
            QQC2.ComboBox {
                Kirigami.FormData.label: qsTr("Blending:")
                visible: root.isLayer
                model: [qsTr("Add light"), qsTr("Cover")]
                currentIndex: root.current.add ? 0 : 1
                onActivated: index => root.editor.setLayerAdds(root.layerIndex, index === 0)
            }
            ColorButton {
                Kirigami.FormData.label: root.isLive ? qsTr("Low:") : qsTr("Primary:")
                description: qsTr("Primary color")
                enabled: root.current.name !== "rainbow"
                value: root.current.primary
                onPicked: color => root.editor.setEffect(root.slot, "primary", color)
            }
            ColorButton {
                Kirigami.FormData.label: root.isLive ? qsTr("High:") : qsTr("Secondary:")
                description: qsTr("Secondary color")
                enabled: root.current.name !== "rainbow"
                value: root.current.secondary
                onPicked: color => root.editor.setEffect(root.slot, "secondary", color)
            }
            QQC2.Slider {
                Kirigami.FormData.label: qsTr("Speed:")
                visible: !root.isLive
                from: 0.2; to: 3; value: root.current.speed
                onMoved: root.editor.setEffect(root.slot, "speed", value)
            }
            QQC2.Slider {
                Kirigami.FormData.label: qsTr("Brightness:")
                from: 0.1; to: 1; value: root.current.intensity
                onMoved: root.editor.setEffect(root.slot, "intensity", value)
            }
            QQC2.Button {
                visible: root.slot !== "startup"
                text: root.editor.screen.playing ? qsTr("Pause preview") : qsTr("Play preview")
                icon.name: root.editor.screen.playing ? "media-playback-pause" : "media-playback-start"
                onClicked: root.editor.screen.setPlaying(!root.editor.screen.playing)
            }
            QQC2.Button {
                visible: root.slot === "startup"
                text: qsTr("Preview")
                icon.name: "media-playback-start"
                onClicked: root.editor.previewStartup()
            }
        }
    }
}

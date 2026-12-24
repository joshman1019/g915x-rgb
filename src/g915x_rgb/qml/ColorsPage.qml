pragma ComponentBehavior: Bound

import QtQuick
import QtQuick.Controls as QQC2
import QtQuick.Layouts
import org.kde.kirigami as Kirigami

GridLayout {
    id: root
    required property var editor
    property color second: "#da4453"
    // The background effect that hides the profile's colors, if any.
    readonly property var covering: editor.effects.find(effect => effect.id === editor.profile.ambient.name)

    columns: width > Kirigami.Units.gridUnit * 36 ? 2 : 1
    columnSpacing: Kirigami.Units.largeSpacing
    rowSpacing: Kirigami.Units.largeSpacing

    Kirigami.InlineMessage {
        objectName: "coveringEffect"
        Layout.fillWidth: true
        Layout.columnSpan: root.columns
        visible: root.covering !== undefined
        type: Kirigami.MessageType.Information
        text: qsTr("The “%1” background effect covers these colors.").arg(root.covering?.label ?? "")
        actions: Kirigami.Action {
            text: qsTr("Turn off effect")
            icon.name: "edit-delete-remove"
            onTriggered: root.editor.setEffect("ambient", "name", "")
        }
    }
    Panel {
        title: qsTr("Select keys")
        Layout.preferredWidth: 3
        GridLayout {
            columns: 2
            Layout.fillWidth: true
            uniformCellWidths: true
            Repeater {
                model: root.editor.profile.groups
                delegate: QQC2.Button {
                    id: groupButton
                    required property var modelData
                    Layout.fillWidth: true
                    Accessible.name: qsTr("Select %1").arg(modelData.label)
                    onClicked: root.editor.selectGroup(modelData.id)
                    leftPadding: Kirigami.Units.largeSpacing
                    rightPadding: Kirigami.Units.largeSpacing
                    contentItem: RowLayout {
                        Rectangle {
                            Layout.preferredWidth: Kirigami.Units.iconSizes.small
                            Layout.preferredHeight: Kirigami.Units.iconSizes.small
                            radius: 3
                            color: groupButton.modelData.color
                            border.color: Kirigami.Theme.disabledTextColor
                        }
                        QQC2.Label { Layout.fillWidth: true; text: groupButton.modelData.label; elide: Text.ElideRight }
                        QQC2.Label { text: groupButton.modelData.count; color: Kirigami.Theme.disabledTextColor }
                    }
                }
            }
        }
    }

    Panel {
        Layout.preferredWidth: 2
        enabled: root.editor.selection.count > 0
        title: root.editor.selection.count === 0 ? qsTr("No keys selected")
            : root.editor.selection.count === 1 ? qsTr("1 key selected")
            : qsTr("%1 keys selected").arg(root.editor.selection.count)
        actions: QQC2.Button { text: qsTr("Deselect"); icon.name: "edit-select-none"; onClicked: root.editor.clearSelection() }

        // Each color, with the button that belongs to it.
        GridLayout {
            columns: 3
            Layout.fillWidth: true
            columnSpacing: Kirigami.Units.largeSpacing

            QQC2.Label { text: qsTr("Color") }
            ColorButton {
                id: first
                Layout.fillWidth: true
                Layout.fillHeight: true
                description: qsTr("Color")
                value: root.editor.selection.color
                onPicked: color => {
                    value = color;
                    root.editor.fill(color);
                }
                Connections {
                    target: root.editor
                    function onSelectionChanged() { first.value = root.editor.selection.color; }
                }
            }
            QQC2.Button {
                Layout.fillWidth: true
                text: qsTr("Use group color")
                icon.name: "edit-reset"
                onClicked: root.editor.resetToGroup()
            }

            QQC2.Label { text: qsTr("Blend to") }
            ColorButton {
                Layout.fillWidth: true
                Layout.fillHeight: true
                description: qsTr("Blend to")
                value: root.second
                onPicked: color => root.second = color
            }
            QQC2.Button {
                Layout.fillWidth: true
                text: qsTr("Blend across")
                icon.name: "color-gradient"
                onClicked: root.editor.blend(first.value.toString(), root.second.toString())
            }
        }
    }
}

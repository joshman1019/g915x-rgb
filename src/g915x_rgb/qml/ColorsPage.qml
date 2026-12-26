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
        actions: QQC2.Button {
            text: qsTr("Same color")
            icon.name: "edit-select"
            enabled: root.editor.selection.count > 0
            onClicked: root.editor.selectSameColor()
            QQC2.ToolTip.text: qsTr("Select every key with the color of the selected ones")
            QQC2.ToolTip.visible: hovered
            QQC2.ToolTip.delay: Kirigami.Units.toolTipDelay
        }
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
                id: blend
                Layout.fillWidth: true
                text: qsTr("Blend…")
                icon.name: "color-gradient"
                down: pressed || directions.visible
                onClicked: directions.popup(this, 0, height)
                function run(direction: string): void {
                    root.editor.blend(first.value.toString(), root.second.toString(), direction);
                }
                QQC2.Menu {
                    id: directions
                    QQC2.MenuItem { text: qsTr("Left to right"); onTriggered: blend.run("across") }
                    QQC2.MenuItem { text: qsTr("Top to bottom"); onTriggered: blend.run("down") }
                    QQC2.MenuItem { text: qsTr("From the middle"); onTriggered: blend.run("outward") }
                }
            }

            QQC2.Label { text: qsTr("Brightness") }
            QQC2.Button { Layout.fillWidth: true; text: qsTr("Darker"); onClicked: root.editor.scaleBrightness(0.8) }
            QQC2.Button { Layout.fillWidth: true; text: qsTr("Brighter"); onClicked: root.editor.scaleBrightness(1.25) }

            QQC2.Label { visible: recent.count > 0; text: qsTr("Recent") }
            Flow {
                visible: recent.count > 0
                Layout.columnSpan: 2
                Layout.fillWidth: true
                spacing: Kirigami.Units.smallSpacing
                Repeater {
                    id: recent
                    model: root.editor.recentColors
                    delegate: QQC2.AbstractButton {
                        required property string modelData
                        width: Kirigami.Units.iconSizes.smallMedium
                        height: width
                        Accessible.name: qsTr("Use color %1").arg(modelData)
                        onClicked: root.editor.fill(modelData)
                        contentItem: Rectangle {
                            radius: Kirigami.Units.cornerRadius
                            color: parent.modelData
                            border.width: parent.hovered || parent.visualFocus ? 2 : 1
                            border.color: parent.hovered || parent.visualFocus ? Kirigami.Theme.highlightColor : Kirigami.Theme.disabledTextColor
                        }
                    }
                }
            }
        }
    }
}

pragma ComponentBehavior: Bound

import QtQuick
import QtQuick.Controls as QQC2
import QtQuick.Layouts
import org.kde.kirigami as Kirigami

GridLayout {
    id: root
    required property var editor
    readonly property var reactive: editor.profile.reactive

    columns: width > Kirigami.Units.gridUnit * 36 ? 2 : 1
    columnSpacing: Kirigami.Units.largeSpacing
    rowSpacing: Kirigami.Units.largeSpacing

    Kirigami.InlineMessage {
        Layout.fillWidth: true
        Layout.columnSpan: root.columns
        visible: root.reactive.effect !== "" && root.editor.status.typing_available === false
        type: Kirigami.MessageType.Warning
        text: qsTr("The service cannot read this keyboard's key presses, so typing effects will not appear.")
        actions: Kirigami.Action {
            text: qsTr("Set up…")
            icon.name: "configure"
            onTriggered: root.editor.setup.open()
        }
    }
    Panel {
        title: qsTr("When a key is pressed")
        Layout.preferredWidth: 2
        GridLayout {
            columns: 3
            Layout.fillWidth: true
            uniformCellWidths: true
            Repeater {
                model: root.editor.typingEffects
                delegate: QQC2.Button {
                    id: choice
                    required property var modelData
                    readonly property bool current: root.reactive.effect === modelData.id
                    Layout.fillWidth: true
                    text: modelData.label
                    checkable: true
                    checked: current
                    icon.name: current ? "checkmark" : ""
                    onClicked: {
                        root.editor.setEffect("reactive", "effect", choice.modelData.id);
                        // Clicking toggles the button; keep it tied to the profile.
                        choice.checked = Qt.binding(() => choice.current);
                    }
                }
            }
        }
        QQC2.Label {
            Layout.fillWidth: true
            wrapMode: Text.Wrap
            color: Kirigami.Theme.disabledTextColor
            text: qsTr("Click keys above to try the effect. While an effect is on, the service reads key presses from this keyboard only. Nothing is stored.")
        }
    }
    Panel {
        title: qsTr("Adjust")
        Layout.preferredWidth: 1
        enabled: root.reactive.effect !== ""
        Kirigami.FormLayout {
            Layout.fillWidth: true
            ColorButton {
                Kirigami.FormData.label: qsTr("Color:")
                description: qsTr("Typing effect color")
                value: root.reactive.color
                onPicked: color => root.editor.setEffect("reactive", "color", color)
            }
            QQC2.Slider {
                Kirigami.FormData.label: qsTr("Strength:")
                from: 0.1; to: 1.5; value: root.reactive.intensity
                onMoved: root.editor.setEffect("reactive", "intensity", value)
            }
        }
    }
}

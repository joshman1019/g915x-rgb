pragma ComponentBehavior: Bound

import QtQuick
import QtQuick.Controls as QQC2
import QtQuick.Layouts
import org.kde.kirigami as Kirigami

Kirigami.ApplicationWindow {
    id: window

    required property var editor
    readonly property var pages: ["colors", "effects", "typing", "gkeys", "rules", "device"]
    property int page: 0
    property bool closing: false

    title: editor.profile.name
    width: Kirigami.Units.gridUnit * 64
    height: Kirigami.Units.gridUnit * 43
    minimumWidth: Kirigami.Units.gridUnit * 36
    minimumHeight: Kirigami.Units.gridUnit * 28
    onPageChanged: editor.screen.setPage(pages[page])

    onClosing: event => {
        if (editor.anyDirty && !closing) {
            event.accepted = false;
            closeDialog.open();
        }
    }

    component ProfileButton: QQC2.ToolButton {
        display: QQC2.AbstractButton.IconOnly
        QQC2.ToolTip.text: text
        QQC2.ToolTip.visible: hovered
        QQC2.ToolTip.delay: Kirigami.Units.toolTipDelay
    }

    pageStack.globalToolBar.style: Kirigami.ApplicationHeaderStyle.ToolBar
    pageStack.initialPage: Kirigami.Page {
        title: window.editor.profile.dirty ? qsTr("%1 (unsaved)").arg(window.editor.profile.name) : window.editor.profile.name
        padding: 0
        actions: [
            Kirigami.Action { text: qsTr("Undo"); icon.name: "edit-undo"; shortcut: StandardKey.Undo; enabled: window.editor.profile.canUndo; onTriggered: window.editor.undo() },
            Kirigami.Action { text: qsTr("Redo"); icon.name: "edit-redo"; shortcut: StandardKey.Redo; enabled: window.editor.profile.canRedo; onTriggered: window.editor.redo() },
            Kirigami.Action { text: qsTr("Save"); icon.name: "document-save"; shortcut: StandardKey.Save; enabled: window.editor.profile.dirty; onTriggered: window.editor.save() }
        ]

        RowLayout {
            anchors.fill: parent
            spacing: 0

            Rectangle {
                Layout.fillHeight: true
                Layout.preferredWidth: Kirigami.Units.gridUnit * 11
                Kirigami.Theme.colorSet: Kirigami.Theme.View
                Kirigami.Theme.inherit: false
                color: Kirigami.Theme.backgroundColor

                ColumnLayout {
                    anchors.fill: parent
                    spacing: 0
                    RowLayout {
                        Layout.margins: Kirigami.Units.smallSpacing
                        Kirigami.Heading { Layout.fillWidth: true; Layout.leftMargin: Kirigami.Units.smallSpacing; level: 4; text: qsTr("Profiles") }
                        ProfileButton { icon.name: "list-add"; text: qsTr("New profile"); onClicked: window.editor.addProfile() }
                        ProfileButton { icon.name: "edit-copy"; text: qsTr("Duplicate profile"); onClicked: window.editor.duplicateProfile() }
                        ProfileButton { icon.name: "edit-rename"; text: qsTr("Rename profile"); onClicked: renameDialog.open() }
                        ProfileButton { icon.name: "edit-delete"; text: qsTr("Delete profile"); enabled: window.editor.profiles.length > 1; onClicked: deleteDialog.open() }
                    }
                    QQC2.ScrollView {
                        Layout.fillWidth: true
                        Layout.fillHeight: true
                        ListView {
                            id: profileList
                            // The row being dragged, and where it would be dropped.
                            property int from: -1
                            property int to: -1
                            model: window.editor.profiles
                            currentIndex: window.editor.profile.index
                            activeFocusOnTab: true
                            Keys.onPressed: event => {
                                const step = event.key === Qt.Key_Up ? -1 : event.key === Qt.Key_Down ? 1 : 0;
                                if (step === 0)
                                    return;
                                const index = window.editor.profile.index;
                                if (event.modifiers & Qt.ControlModifier)
                                    window.editor.moveProfile(index, index + step);
                                else
                                    window.editor.selectProfile(index + step);
                                event.accepted = true;
                            }
                            delegate: QQC2.ItemDelegate {
                                id: row
                                required property var modelData
                                required property int index
                                width: ListView.view.width
                                highlighted: index === window.editor.profile.index
                                Accessible.name: modelData.name
                                focusPolicy: Qt.NoFocus     // the list has it, and survives changes
                                onClicked: {
                                    profileList.forceActiveFocus();
                                    window.editor.selectProfile(index);
                                }
                                z: dragging.active ? 1 : 0
                                transform: Translate {
                                    y: dragging.active ? dragging.activeTranslation.y
                                        : row.index > profileList.from && row.index <= profileList.to ? -row.height
                                        : row.index < profileList.from && row.index >= profileList.to ? row.height : 0
                                }
                                DragHandler {
                                    id: dragging
                                    target: null
                                    xAxis.enabled: false
                                    onActiveTranslationChanged: if (active) {
                                        const place = row.index + Math.round(activeTranslation.y / row.height);
                                        profileList.to = Math.max(0, Math.min(profileList.count - 1, place));
                                    }
                                    onActiveChanged: {
                                        if (active) {
                                            profileList.from = profileList.to = row.index;
                                            return;
                                        }
                                        const from = profileList.from, to = profileList.to;
                                        profileList.from = profileList.to = -1;
                                        window.editor.moveProfile(from, to);
                                    }
                                }
                                contentItem: ColumnLayout {
                                    QQC2.Label {
                                        Layout.fillWidth: true
                                        text: row.modelData.dirty ? row.modelData.name + " *" : row.modelData.name
                                        textFormat: Text.PlainText
                                        elide: Text.ElideRight
                                    }
                                    Row {
                                        Layout.fillWidth: true
                                        Repeater {
                                            model: row.modelData.strip
                                            delegate: Rectangle {
                                                required property var modelData
                                                width: (row.width - row.leftPadding - row.rightPadding) / row.modelData.strip.length
                                                height: 4
                                                color: modelData
                                            }
                                        }
                                    }
                                }
                            }
                        }
                    }
                    QQC2.Label {
                        Layout.margins: Kirigami.Units.largeSpacing
                        color: Kirigami.Theme.disabledTextColor
                        text: {
                            const s = window.editor.status;
                            if (!s.connected)
                                return qsTr("Keyboard not connected");
                            return s.battery_percent >= 0 ? qsTr("Connected\nBattery %1%").arg(s.battery_percent) : qsTr("Connected");
                        }
                    }
                }
            }
            Kirigami.Separator { Layout.fillHeight: true }

            ColumnLayout {
                Layout.fillWidth: true
                Layout.fillHeight: true
                spacing: 0

                QQC2.TabBar {
                    Layout.fillWidth: true
                    currentIndex: window.page
                    onCurrentIndexChanged: window.page = currentIndex
                    QQC2.TabButton { text: qsTr("Colors"); icon.name: "color-management" }
                    QQC2.TabButton { text: qsTr("Effects"); icon.name: "media-playback-start" }
                    QQC2.TabButton { text: qsTr("Typing"); icon.name: "input-keyboard" }
                    QQC2.TabButton { text: qsTr("G keys"); icon.name: "input-gaming" }
                    QQC2.TabButton { text: qsTr("App rules"); icon.name: "preferences-system-windows" }
                    QQC2.TabButton { text: qsTr("Device"); icon.name: "configure" }
                }
                KeyboardView {
                    id: keyboard
                    editor: window.editor
                    visible: window.page < 3
                    showSelection: window.page === 0
                    Layout.fillWidth: true
                    Layout.margins: Kirigami.Units.largeSpacing
                    Layout.maximumHeight: window.height * 0.5
                    Layout.preferredHeight: implicitHeight
                }
                Kirigami.Separator { Layout.fillWidth: true; visible: window.page < 3 }
                QQC2.ScrollView {
                    id: scroll
                    Layout.fillWidth: true
                    Layout.fillHeight: true
                    contentWidth: availableWidth
                    leftPadding: Kirigami.Units.gridUnit
                    rightPadding: Kirigami.Units.gridUnit
                    topPadding: Kirigami.Units.largeSpacing
                    bottomPadding: Kirigami.Units.largeSpacing

                    Loader {
                        width: scroll.availableWidth
                        sourceComponent: [colorsPage, effectsPage, typingPage, gkeysPage, rulesPage, devicePage][window.page]
                    }
                }
            }
        }
    }

    Component { id: colorsPage; ColorsPage { editor: window.editor } }
    Component { id: effectsPage; EffectsPage { editor: window.editor } }
    Component { id: typingPage; TypingPage { editor: window.editor } }
    Component { id: gkeysPage; GKeysPage { editor: window.editor } }
    Component { id: rulesPage; RulesPage { editor: window.editor } }
    Component { id: devicePage; DevicePage { editor: window.editor } }

    Kirigami.PromptDialog {
        id: renameDialog
        title: qsTr("Rename profile")
        standardButtons: Kirigami.Dialog.Ok | Kirigami.Dialog.Cancel
        onOpened: {
            nameField.text = window.editor.profile.name;
            nameField.selectAll();
            nameField.forceActiveFocus();
        }
        onAccepted: window.editor.renameProfile(nameField.text)
        QQC2.TextField {
            id: nameField
            maximumLength: 60
            Accessible.name: qsTr("Profile name")
            onAccepted: renameDialog.accept()
        }
    }
    Kirigami.PromptDialog {
        id: deleteDialog
        property var uses: ({})
        // What else the deletion changes, one line each.
        readonly property var effects: [
            uses.rules?.length ? qsTr("App rules removed: %1").arg(uses.rules.join(", ")) : "",
            uses.gkeys?.length ? qsTr("G keys cleared: %1").arg(uses.gkeys.join(", ")) : "",
            uses.fallback ? qsTr("Applications without a rule will keep the last chosen profile.") : "",
            uses.lock ? qsTr("The lighting will turn off when the screen locks.") : ""
        ].filter(text => text !== "")
        title: qsTr("Delete profile")
        subtitle: qsTr("Delete “%1”?").arg(window.editor.profile.name)
        standardButtons: Kirigami.Dialog.Ok | Kirigami.Dialog.Cancel
        onAboutToShow: uses = window.editor.profileUses()
        onAccepted: window.editor.deleteProfile()
        QQC2.Label {
            Layout.fillWidth: true
            visible: deleteDialog.effects.length > 0
            wrapMode: Text.Wrap
            textFormat: Text.PlainText
            text: deleteDialog.effects.join("\n")
        }
    }
    Kirigami.PromptDialog {
        id: closeDialog
        title: qsTr("Unsaved changes")
        subtitle: qsTr("Save your changes before closing?")
        standardButtons: Kirigami.Dialog.Save | Kirigami.Dialog.Discard | Kirigami.Dialog.Cancel
        onAccepted: if (window.editor.saveAll()) { window.closing = true; window.close(); }
        onDiscarded: { window.closing = true; window.close(); }
    }

    Connections {
        target: window.editor
        function onMessage(text) { window.showPassiveNotification(text, "long"); }
        function onProfileDeleted(name) {
            window.showPassiveNotification(qsTr("Deleted “%1”").arg(name), "long", qsTr("Undo"),
                                           () => window.editor.undoDelete());
        }
    }
}

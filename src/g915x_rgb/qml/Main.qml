pragma ComponentBehavior: Bound

import QtQuick
import QtQuick.Controls as QQC2
import QtQuick.Dialogs
import QtQuick.Layouts
import org.kde.kirigami as Kirigami
import G915X

Kirigami.ApplicationWindow {
    id: window

    required property var editor
    // The first three belong to the profile; the rest apply whichever profile is on.
    readonly property var pages: ["colors", "effects", "typing", "gkeys", "rules", "schedule", "device"]
    property int page: 0
    readonly property bool editingProfile: page < 3
    readonly property var settings: [
        { page: 3, text: qsTr("G keys"), icon: "input-gaming" },
        { page: 4, text: qsTr("App rules"), icon: "preferences-system-windows" },
        { page: 5, text: qsTr("Schedule"), icon: "clock" },
        { page: 6, text: qsTr("Device"), icon: "configure" }
    ]
    property bool closing: false
    // Closing ends the app, even with a tray icon.
    property bool quitting: false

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
            return;
        }
        // With a tray icon the window is only hidden, and may be shown again.
        closing = false;
        editor.windowClosed();
        if (quitting)
            Qt.quit();
    }

    pageStack.globalToolBar.style: Kirigami.ApplicationHeaderStyle.ToolBar
    pageStack.initialPage: Kirigami.Page {
        title: !window.editingProfile ? window.settings[window.page - 3].text
            : window.editor.profile.dirty ? qsTr("%1 (unsaved)").arg(window.editor.profile.name) : window.editor.profile.name
        padding: 0
        actions: [
            Kirigami.Action { visible: window.editingProfile; text: qsTr("Undo"); icon.name: "edit-undo"; shortcut: StandardKey.Undo; enabled: window.editor.profile.canUndo; onTriggered: window.editor.undo() },
            Kirigami.Action { visible: window.editingProfile; text: qsTr("Redo"); icon.name: "edit-redo"; shortcut: StandardKey.Redo; enabled: window.editor.profile.canRedo; onTriggered: window.editor.redo() },
            Kirigami.Action { visible: window.editingProfile; text: qsTr("Save"); icon.name: "document-save"; shortcut: StandardKey.Save; enabled: window.editor.profile.dirty; onTriggered: window.editor.save() }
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
                        IconButton { icon.name: "list-add"; text: qsTr("New profile"); onClicked: newDialog.open() }
                        IconButton {
                            icon.name: "overflow-menu"
                            text: qsTr("More for profiles")
                            down: pressed || profileMenu.visible
                            onClicked: profileMenu.popup(this, 0, height)
                            QQC2.Menu {
                                id: profileMenu
                                QQC2.MenuItem { icon.name: "edit-copy"; text: qsTr("Duplicate…"); onTriggered: duplicateDialog.open() }
                                QQC2.MenuItem { icon.name: "edit-rename"; text: qsTr("Rename…"); onTriggered: renameDialog.open() }
                                QQC2.MenuItem { icon.name: "edit-delete"; text: qsTr("Delete…"); enabled: window.editor.profiles.length > 1; onTriggered: deleteDialog.open() }
                                QQC2.MenuSeparator {}
                                QQC2.MenuItem { icon.name: "document-import"; text: qsTr("Import…"); onTriggered: importDialog.open() }
                                QQC2.MenuItem { icon.name: "document-export"; text: qsTr("Export…"); onTriggered: exportDialog.choose(false) }
                                QQC2.MenuItem { icon.name: "document-export"; text: qsTr("Export all…"); onTriggered: exportDialog.choose(true) }
                            }
                        }
                    }
                    QQC2.ScrollView {
                        Layout.fillWidth: true
                        Layout.fillHeight: true
                        ListView {
                            id: profileList
                            clip: true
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
                                highlighted: window.editingProfile && index === window.editor.profile.index
                                Accessible.name: modelData.name
                                focusPolicy: Qt.NoFocus     // the list has it, and survives changes
                                onClicked: {
                                    profileList.forceActiveFocus();
                                    window.editor.selectProfile(index);
                                    if (!window.editingProfile)
                                        window.page = 0;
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
                                        font.bold: row.index === window.editor.profile.index
                                        text: row.modelData.dirty ? row.modelData.name + " *" : row.modelData.name
                                        textFormat: Text.PlainText
                                        elide: Text.ElideRight
                                    }
                                    Thumbnail {
                                        Layout.fillWidth: true
                                        Layout.preferredHeight: Kirigami.Units.gridUnit * 2
                                        look: row.modelData.look
                                        playing: row.hovered
                                    }
                                }
                            }
                        }
                    }
                    Kirigami.Separator { Layout.fillWidth: true }
                    Kirigami.Heading { Layout.margins: Kirigami.Units.largeSpacing; Layout.bottomMargin: Kirigami.Units.smallSpacing; level: 4; text: qsTr("All profiles") }
                    Repeater {
                        model: window.settings
                        delegate: QQC2.ItemDelegate {
                            required property var modelData
                            Layout.fillWidth: true
                            text: modelData.text
                            icon.name: modelData.icon
                            highlighted: window.page === modelData.page
                            onClicked: window.page = modelData.page
                        }
                    }
                    Kirigami.Separator { Layout.fillWidth: true; Layout.topMargin: Kirigami.Units.smallSpacing }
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
                    visible: window.editingProfile
                    Layout.fillWidth: true
                    // Not set while hidden, so the last profile page stays marked.
                    Binding on currentIndex { when: window.editingProfile; value: window.page; restoreMode: Binding.RestoreNone }
                    QQC2.TabButton { text: qsTr("Colors"); icon.name: "color-management"; onClicked: window.page = 0 }
                    QQC2.TabButton { text: qsTr("Effects"); icon.name: "media-playback-start"; onClicked: window.page = 1 }
                    QQC2.TabButton { text: qsTr("Typing"); icon.name: "input-keyboard"; onClicked: window.page = 2 }
                }
                KeyboardView {
                    id: keyboard
                    editor: window.editor
                    visible: window.page < 4
                    choosing: window.page === 0 ? "keys" : window.page === 3 ? "gkeys" : ""
                    Layout.fillWidth: true
                    Layout.margins: Kirigami.Units.largeSpacing
                    Layout.maximumHeight: window.height * 0.5
                    Layout.preferredHeight: implicitHeight
                }
                QQC2.ScrollView {
                    id: scroll
                    Layout.fillWidth: true
                    Layout.fillHeight: true
                    contentWidth: availableWidth
                    leftPadding: Kirigami.Units.largeSpacing
                    rightPadding: Kirigami.Units.largeSpacing + effectiveScrollBarWidth
                    topPadding: Kirigami.Units.largeSpacing
                    bottomPadding: Kirigami.Units.largeSpacing

                    Loader {
                        width: scroll.availableWidth
                        sourceComponent: [colorsPage, effectsPage, typingPage, gkeysPage, rulesPage, schedulePage, devicePage][window.page]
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
    Component { id: schedulePage; SchedulePage { editor: window.editor } }
    Component { id: devicePage; DevicePage { editor: window.editor } }

    NewProfileDialog {
        id: newDialog
        editor: window.editor
    }
    NameDialog {
        id: duplicateDialog
        title: qsTr("Duplicate profile")
        description: qsTr("Name of the copy")
        initial: qsTr("%1 copy").arg(window.editor.profile.name)
        onNamed: name => window.editor.duplicateProfile(name)
    }
    FileDialog {
        id: importDialog
        title: qsTr("Import profiles")
        nameFilters: [qsTr("Profiles (*.json)"), qsTr("All files (*)")]
        onAccepted: window.editor.importProfiles(selectedFile)
    }
    FileDialog {
        id: exportDialog
        property bool every
        function choose(all: bool): void {
            every = all;
            const name = all ? qsTr("G915 X profiles") : window.editor.profile.name.replace(/[\/\\]/g, "_");
            selectedFile = currentFolder + "/" + encodeURIComponent(name + ".json");
            open();
        }
        title: every ? qsTr("Export all profiles") : qsTr("Export profile")
        fileMode: FileDialog.SaveFile
        defaultSuffix: "json"
        nameFilters: [qsTr("Profiles (*.json)")]
        onAccepted: window.editor.exportProfiles(selectedFile, every)
    }
    NameDialog {
        id: renameDialog
        title: qsTr("Rename profile")
        description: qsTr("Profile name")
        initial: window.editor.profile.name
        onNamed: name => window.editor.renameProfile(name)
    }
    Kirigami.PromptDialog {
        id: deleteDialog
        property var uses: ({})
        // What else the deletion changes, one line each.
        readonly property var effects: [
            uses.rules?.length ? qsTr("App rules removed: %1").arg(uses.rules.join(", ")) : "",
            uses.gkeyRules?.length ? qsTr("App rules that will only choose G keys: %1").arg(uses.gkeyRules.join(", ")) : "",
            uses.gkeys?.length ? qsTr("G keys cleared: %1").arg(uses.gkeys.join(", ")) : "",
            uses.times?.length ? qsTr("Removed from the schedule: %1").arg(uses.times.join(", ")) : "",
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
        onRejected: window.quitting = false
        onDiscarded: { window.editor.discardAll(); window.closing = true; closeDialog.close(); window.close(); }
    }

    SetupDialog {
        id: setupDialog
        editor: window.editor
    }
    Component.onCompleted: if (editor.setup.needed) setupDialog.open()

    Connections {
        target: window.editor.setup
        function onOpenRequested() { setupDialog.open(); }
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

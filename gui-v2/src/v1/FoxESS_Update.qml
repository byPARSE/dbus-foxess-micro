// dbus-foxess-micro: software update from the GUI (Settings -> Integrations ->
// UI plugins -> FoxESS, and from the device page "FoxESS").
// For gui-v2 v1.2.14 .. v1.3.x (Venus OS 3.70 .. 3.8x), gui-v2's internal types.
// Values come from com.victronenergy.foxessmicro (foxess/updater.py).
import QtQuick
import Victron.VenusOS

Page {
	id: root

	readonly property string svc: BackendConnection.serviceUidForType("foxessmicro")
	readonly property bool running: installed.valid
	readonly property int updState: stateItem.valid ? stateItem.value : 0
	readonly property bool develop: channel.valid && channel.value === 1
	readonly property bool backToStable: isSwitch.valid && isSwitch.value === 1
	readonly property bool hasAvailable: available.valid && available.value !== ""
	readonly property bool busy: updState === 1 || updState === 2
	// stable: a newer release; develop: another commit than the installed one (the service decides)
	readonly property bool canInstall: running && hasAvailable && !busy && isNewer.valid && isNewer.value === 1

	function withCommit(version, commit) {
		return "v" + version + (commit.valid && commit.value !== "" ? " (" + commit.value + ")" : "")
	}

	function stateText(s) {
		switch (s) {
		case 1: return qsTrId("foxessmicro_state_checking")
		case 2: return qsTrId("foxessmicro_state_updating")
		case 3: return qsTrId("foxessmicro_state_updated")
		case 4: return qsTrId("foxessmicro_state_update_failed")
		case 5: return qsTrId("foxessmicro_state_check_failed")
		}
		if (!root.hasAvailable) return "--"
		if (root.backToStable) return qsTrId("foxessmicro_state_develop_installed")
		if (isNewer.valid && isNewer.value === 1) return qsTrId("foxessmicro_state_update_available")
		return qsTrId("foxessmicro_state_up_to_date")
	}

	//% "Software update"
	title: qsTrId("foxessmicro_update_title")

	VeQuickItem { id: installed; uid: root.svc + "/Update/Installed" }
	VeQuickItem { id: channel; uid: root.svc + "/Update/Channel" }
	VeQuickItem { id: available; uid: root.svc + "/Update/Available" }
	VeQuickItem { id: availableCommit; uid: root.svc + "/Update/AvailableCommit" }
	VeQuickItem { id: installedCommit; uid: root.svc + "/Update/InstalledCommit" }
	VeQuickItem { id: isNewer; uid: root.svc + "/Update/IsNewer" }
	VeQuickItem { id: isSwitch; uid: root.svc + "/Update/IsSwitch" }
	VeQuickItem { id: lastCheck; uid: root.svc + "/Update/LastCheck" }
	VeQuickItem { id: stateItem; uid: root.svc + "/Update/State" }
	VeQuickItem { id: message; uid: root.svc + "/Update/Message" }
	VeQuickItem { id: checkCmd; uid: root.svc + "/Update/Check" }
	VeQuickItem { id: installCmd; uid: root.svc + "/Update/Install" }

	GradientListView {
		model: VisibleItemModel {
			ListText {
				text: qsTrId("foxessmicro_not_running")
				preferredVisible: !root.running
			}

			ListText {
				text: qsTrId("foxessmicro_installed")
				secondaryText: installed.valid ? root.withCommit(installed.value, installedCommit) : "--"
				preferredVisible: root.running
			}

			ListRadioButtonGroup {
				text: qsTrId("foxessmicro_channel")
				dataItem.uid: BackendConnection.serviceUidForType("settings") + "/Settings/FoxEssMicro/UpdateChannel"
				optionModel: [
					{ display: qsTrId("foxessmicro_channel_stable"), value: 0 },
					{ display: qsTrId("foxessmicro_channel_develop"), value: 1 }
				]
				writeAccessLevel: VenusOS.User_AccessType_Installer
				preferredVisible: root.running
			}

			ListText {
				text: qsTrId("foxessmicro_available")
				secondaryText: root.hasAvailable ? root.withCommit(available.value, availableCommit) : "--"
				preferredVisible: root.running
			}

			ListText {
				text: qsTrId("foxessmicro_last_check")
				secondaryText: lastCheck.valid && lastCheck.value > 0
						? new Date(lastCheck.value * 1000).toLocaleString(Qt.locale(), Locale.ShortFormat)
						: "--"
				preferredVisible: root.running
			}

			ListText {
				text: CommonWords.status
				secondaryText: root.stateText(root.updState)
				caption: (message.valid ? message.value : "") + (root.updState === 3 ? "\n" + qsTrId("foxessmicro_reload_hint") : "")
				preferredVisible: root.running
			}

			ListButton {
				text: qsTrId("foxessmicro_check_now")
				secondaryText: qsTrId("foxessmicro_check")
				writeAccessLevel: VenusOS.User_AccessType_User
				preferredVisible: root.running && !root.busy
				onClicked: checkCmd.setValue(1)
			}

			ListButton {
				text: root.develop ? qsTrId("foxessmicro_install_develop")
						: root.backToStable ? qsTrId("foxessmicro_back_to_stable") : qsTrId("foxessmicro_install_update")
				secondaryText: root.withCommit(available.value, availableCommit)
				caption: (root.develop ? qsTrId("foxessmicro_develop_warning")
					: root.backToStable ? qsTrId("foxessmicro_back_to_stable_hint") : qsTrId("foxessmicro_install_hint"))
					+ "\n" + qsTrId("foxessmicro_reload_hint")
				writeAccessLevel: VenusOS.User_AccessType_Installer
				preferredVisible: root.canInstall
				onClicked: installCmd.setValue(1)
			}
		}
	}
}

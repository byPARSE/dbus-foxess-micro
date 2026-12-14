// dbus-foxess-micro: software update from the GUI (Settings -> Integrations ->
// UI plugins -> FoxESS, and from the device page "FoxESS").
// For gui-v2 v1.4.3+ (Venus OS 3.90+), stable plugin API Victron.GuiPlugins.
// Values come from com.victronenergy.foxessmicro (foxess/updater.py).
import QtQuick
import Victron.GuiPlugins

PluginPage {
	id: root

	readonly property bool running: installed.dataItem.valid
	readonly property int updState: stateItem.dataItem.valid ? stateItem.dataItem.value : 0
	readonly property bool develop: channel.dataItem.valid && channel.dataItem.value === 1
	readonly property bool backToStable: isSwitch.dataItem.valid && isSwitch.dataItem.value === 1
	readonly property bool hasAvailable: available.dataItem.valid && available.dataItem.value !== ""
	readonly property bool busy: updState === 1 || updState === 2
	// stable: a newer release; develop: another commit than the installed one (the service decides)
	readonly property bool canInstall: running && hasAvailable && !busy
			&& isNewer.dataItem.valid && isNewer.dataItem.value === 1

	function withCommit(version, commitItem) {
		const c = commitItem.dataItem
		return "v" + version + (c.valid && c.value !== "" ? " (" + c.value + ")" : "")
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
		if (isNewer.dataItem.valid && isNewer.dataItem.value === 1) return qsTrId("foxessmicro_state_update_available")
		return qsTrId("foxessmicro_state_up_to_date")
	}

	//% "Software update"
	title: qsTrId("foxessmicro_update_title")

	PluginItemListView {
		PluginListText {
			text: qsTrId("foxessmicro_not_running")
			preferredVisible: !root.running
		}

		PluginListText {
			id: installed
			text: qsTrId("foxessmicro_installed")
			dataItem.serviceType: "foxessmicro"
			dataItem.path: "/Update/Installed"
			secondaryText: dataItem.valid ? root.withCommit(dataItem.value, installedCommit) : "--"
			preferredVisible: root.running
		}

		PluginListRadioButtonGroup {
			text: qsTrId("foxessmicro_channel")
			dataItem.serviceType: "settings"
			dataItem.path: "/Settings/FoxEssMicro/UpdateChannel"
			optionModel: [
				{ display: qsTrId("foxessmicro_channel_stable"), value: 0 },
				{ display: qsTrId("foxessmicro_channel_develop"), value: 1 }
			]
			writeAccessLevel: PluginAccessLevel.Installer
			preferredVisible: root.running
		}

		PluginListText {
			id: available
			text: qsTrId("foxessmicro_available")
			dataItem.serviceType: "foxessmicro"
			dataItem.path: "/Update/Available"
			secondaryText: root.hasAvailable ? root.withCommit(dataItem.value, availableCommit) : "--"
			preferredVisible: root.running
		}

		PluginListText {
			id: lastCheck
			text: qsTrId("foxessmicro_last_check")
			dataItem.serviceType: "foxessmicro"
			dataItem.path: "/Update/LastCheck"
			secondaryText: dataItem.valid && dataItem.value > 0
					? new Date(dataItem.value * 1000).toLocaleString(Qt.locale(), Locale.ShortFormat)
					: "--"
			preferredVisible: root.running
		}

		PluginListText {
			id: stateItem
			text: PluginWords.status
			dataItem.serviceType: "foxessmicro"
			dataItem.path: "/Update/State"
			secondaryText: root.stateText(root.updState)
			caption: (message.dataItem.valid ? message.dataItem.value : "") + (root.updState === 3 ? "\n" + qsTrId("foxessmicro_reload_hint") : "")
			preferredVisible: root.running
		}

		PluginListButton {
			text: qsTrId("foxessmicro_check_now")
			secondaryText: qsTrId("foxessmicro_check")
			writeAccessLevel: PluginAccessLevel.User
			preferredVisible: root.running && !root.busy
			onClicked: checkCmd.dataItem.setValue(1)
		}

		PluginListButton {
			text: root.develop ? qsTrId("foxessmicro_install_develop")
					: root.backToStable ? qsTrId("foxessmicro_back_to_stable") : qsTrId("foxessmicro_install_update")
			secondaryText: root.withCommit(available.dataItem.value, availableCommit)
			caption: (root.develop ? qsTrId("foxessmicro_develop_warning")
					: root.backToStable ? qsTrId("foxessmicro_back_to_stable_hint") : qsTrId("foxessmicro_install_hint"))
					+ "\n" + qsTrId("foxessmicro_reload_hint")
			writeAccessLevel: PluginAccessLevel.Installer
			preferredVisible: root.canInstall
			onClicked: installCmd.dataItem.setValue(1)
		}

		// values only, not shown
		PluginListText {
			id: channel
			dataItem.serviceType: "foxessmicro"
			dataItem.path: "/Update/Channel"
			preferredVisible: false
		}
		PluginListText {
			id: availableCommit
			dataItem.serviceType: "foxessmicro"
			dataItem.path: "/Update/AvailableCommit"
			preferredVisible: false
		}
		PluginListText {
			id: installedCommit
			dataItem.serviceType: "foxessmicro"
			dataItem.path: "/Update/InstalledCommit"
			preferredVisible: false
		}
		PluginListText {
			id: isSwitch
			dataItem.serviceType: "foxessmicro"
			dataItem.path: "/Update/IsSwitch"
			preferredVisible: false
		}
		PluginListText {
			id: isNewer
			dataItem.serviceType: "foxessmicro"
			dataItem.path: "/Update/IsNewer"
			preferredVisible: false
		}
		PluginListText {
			id: message
			dataItem.serviceType: "foxessmicro"
			dataItem.path: "/Update/Message"
			preferredVisible: false
		}
		PluginListText {
			id: checkCmd
			dataItem.serviceType: "foxessmicro"
			dataItem.path: "/Update/Check"
			preferredVisible: false
		}
		PluginListText {
			id: installCmd
			dataItem.serviceType: "foxessmicro"
			dataItem.path: "/Update/Install"
			preferredVisible: false
		}
	}
}

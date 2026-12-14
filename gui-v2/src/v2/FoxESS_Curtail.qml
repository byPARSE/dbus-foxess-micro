// dbus-foxess-micro: feed-in curtailment (§9 EEG) by a GX digital input.
// For gui-v2 v1.4.3+ (Venus OS 3.90+), stable plugin API Victron.GuiPlugins.
// Values come from com.victronenergy.foxessmicro (foxess/curtail.py), the
// settings are in localsettings under /Settings/FoxEssMicro/Curtail.
import QtQuick
import Victron.GuiPlugins

PluginPage {
	id: root

	readonly property bool running: stateItem.dataItem.valid
	readonly property int curState: stateItem.dataItem.valid ? stateItem.dataItem.value : 0
	readonly property bool on: enabledItem.dataItem.valid && enabledItem.dataItem.value === 1
	readonly property int inputNo: inputItem.dataItem.valid ? inputItem.dataItem.value : 1
	readonly property bool genericIO: inputType.dataItem.valid && inputType.dataItem.value === 10

	// dbus-digitalinputs INPUTTYPES
	readonly property var typeNames: ["Disabled", "Pulse meter", "Door alarm", "Bilge pump", "Bilge alarm",
		"Burglar alarm", "Smoke alarm", "Fire alarm", "CO2 alarm", "Generator", "Generic I/O", "Touch enable"]

	function stateText(s) {
		switch (s) {
		case 1: return qsTrId("foxessmicro_curtail_standby")
		case 2: return qsTrId("foxessmicro_curtail_active").arg(power.dataItem.valid ? power.dataItem.value : "--")
		case 3: return qsTrId("foxessmicro_curtail_no_input")
		}
		return qsTrId("foxessmicro_curtail_off")
	}

	//% "Feed-in limit (§9 EEG)"
	title: qsTrId("foxessmicro_curtail_title")

	PluginItemListView {
		PluginListText {
			text: qsTrId("foxessmicro_not_running")
			preferredVisible: !root.running
		}

		PluginListText {
			id: stateItem
			text: PluginWords.status
			dataItem.serviceType: "foxessmicro"
			dataItem.path: "/Curtail/State"
			secondaryText: root.stateText(root.curState)
			caption: message.dataItem.valid ? message.dataItem.value : ""
			preferredVisible: root.running
		}

		PluginListSwitch {
			id: enabledItem
			text: qsTrId("foxessmicro_curtail_enable")
			caption: qsTrId("foxessmicro_curtail_enable_hint")
			dataItem.serviceType: "settings"
			dataItem.path: "/Settings/FoxEssMicro/Curtail/Enabled"
			writeAccessLevel: PluginAccessLevel.Installer
			preferredVisible: root.running
		}

		PluginListRadioButtonGroup {
			id: inputItem
			text: qsTrId("foxessmicro_curtail_input")
			dataItem.serviceType: "settings"
			dataItem.path: "/Settings/FoxEssMicro/Curtail/Input"
			optionModel: [
				{ display: qsTrId("foxessmicro_curtail_input_n").arg(1), value: 1 },
				{ display: qsTrId("foxessmicro_curtail_input_n").arg(2), value: 2 },
				{ display: qsTrId("foxessmicro_curtail_input_n").arg(3), value: 3 },
				{ display: qsTrId("foxessmicro_curtail_input_n").arg(4), value: 4 }
			]
			writeAccessLevel: PluginAccessLevel.Installer
			preferredVisible: root.running && root.on
		}

		PluginListRadioButtonGroup {
			text: qsTrId("foxessmicro_curtail_active_when")
			dataItem.serviceType: "settings"
			dataItem.path: "/Settings/FoxEssMicro/Curtail/ActiveWhen"
			optionModel: [
				{ display: qsTrId("foxessmicro_contact_closed"), value: 0 },
				{ display: qsTrId("foxessmicro_contact_open"), value: 1 }
			]
			writeAccessLevel: PluginAccessLevel.Installer
			preferredVisible: root.running && root.on
		}

		PluginListSpinBox {
			text: qsTrId("foxessmicro_curtail_power")
			caption: qsTrId("foxessmicro_curtail_power_hint")
			dataItem.serviceType: "settings"
			dataItem.path: "/Settings/FoxEssMicro/Curtail/Power"
			suffix: "W"
			from: 0
			to: 100000
			stepSize: 50
			writeAccessLevel: PluginAccessLevel.Installer
			preferredVisible: root.running && root.on
		}

		PluginListText {
			id: contact
			text: qsTrId("foxessmicro_curtail_contact").arg(root.inputNo)
			dataItem.serviceType: "foxessmicro"
			dataItem.path: "/Curtail/Contact"
			secondaryText: dataItem.valid ? (dataItem.value === 1 ? qsTrId("foxessmicro_contact_closed")
					: qsTrId("foxessmicro_contact_open")) : "--"
			caption: root.genericIO ? "" : qsTrId("foxessmicro_curtail_type_hint")
					.arg(inputType.dataItem.valid && inputType.dataItem.value >= 0
						&& inputType.dataItem.value < root.typeNames.length ? root.typeNames[inputType.dataItem.value] : "--")
			preferredVisible: root.running && root.on
		}

		PluginListButton {
			text: qsTrId("foxessmicro_curtail_set_generic").arg(root.inputNo)
			secondaryText: qsTrId("foxessmicro_curtail_set")
			writeAccessLevel: PluginAccessLevel.Installer
			preferredVisible: root.running && root.on && inputType.dataItem.valid && !root.genericIO
			onClicked: setGeneric.dataItem.setValue(1)
		}

		// values only, not shown
		PluginListText { id: power; dataItem.serviceType: "foxessmicro"; dataItem.path: "/Curtail/Power"; preferredVisible: false }
		PluginListText { id: message; dataItem.serviceType: "foxessmicro"; dataItem.path: "/Curtail/Message"; preferredVisible: false }
		PluginListText { id: inputType; dataItem.serviceType: "foxessmicro"; dataItem.path: "/Curtail/InputType"; preferredVisible: false }
		PluginListText { id: setGeneric; dataItem.serviceType: "foxessmicro"; dataItem.path: "/Curtail/SetGenericIO"; preferredVisible: false }
	}
}

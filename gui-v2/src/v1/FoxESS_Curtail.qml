// dbus-foxess-micro: feed-in curtailment (§9 EEG) by a GX digital input.
// For gui-v2 v1.2.14 .. v1.3.x (Venus OS 3.70 .. 3.8x), gui-v2's internal types.
// Values come from com.victronenergy.foxessmicro (foxess/curtail.py), the
// settings are in localsettings under /Settings/FoxEssMicro/Curtail.
import QtQuick
import Victron.VenusOS

Page {
	id: root

	readonly property string svc: BackendConnection.serviceUidForType("foxessmicro")
	readonly property string settingsPath: BackendConnection.serviceUidForType("settings") + "/Settings/FoxEssMicro/Curtail"
	readonly property bool running: stateItem.valid
	readonly property int curState: stateItem.valid ? stateItem.value : 0
	readonly property bool on: enabledItem.valid && enabledItem.value === 1
	readonly property int inputNo: inputItem.valid ? inputItem.value : 1
	readonly property bool genericIO: inputType.valid && inputType.value === 10

	// dbus-digitalinputs INPUTTYPES
	readonly property var typeNames: ["Disabled", "Pulse meter", "Door alarm", "Bilge pump", "Bilge alarm",
		"Burglar alarm", "Smoke alarm", "Fire alarm", "CO2 alarm", "Generator", "Generic I/O", "Touch enable"]

	function stateText(s) {
		switch (s) {
		case 1: return qsTrId("foxessmicro_curtail_standby")
		case 2: return qsTrId("foxessmicro_curtail_active").arg(power.valid ? power.value : "--")
		case 3: return qsTrId("foxessmicro_curtail_no_input")
		}
		return qsTrId("foxessmicro_curtail_off")
	}

	//% "Feed-in limit (§9 EEG)"
	title: qsTrId("foxessmicro_curtail_title")

	GradientListView {
		model: VisibleItemModel {
			ListText {
				text: qsTrId("foxessmicro_not_running")
				preferredVisible: !root.running
			}

			ListText {
				text: CommonWords.status
				secondaryText: root.stateText(root.curState)
				caption: message.valid ? message.value : ""
				preferredVisible: root.running
			}

			ListSwitch {
				text: qsTrId("foxessmicro_curtail_enable")
				caption: qsTrId("foxessmicro_curtail_enable_hint")
				dataItem.uid: root.settingsPath + "/Enabled"
				writeAccessLevel: VenusOS.User_AccessType_Installer
				preferredVisible: root.running
			}

			ListRadioButtonGroup {
				text: qsTrId("foxessmicro_curtail_input")
				dataItem.uid: root.settingsPath + "/Input"
				optionModel: [
					{ display: qsTrId("foxessmicro_curtail_input_n").arg(1), value: 1 },
					{ display: qsTrId("foxessmicro_curtail_input_n").arg(2), value: 2 },
					{ display: qsTrId("foxessmicro_curtail_input_n").arg(3), value: 3 },
					{ display: qsTrId("foxessmicro_curtail_input_n").arg(4), value: 4 }
				]
				writeAccessLevel: VenusOS.User_AccessType_Installer
				preferredVisible: root.running && root.on
			}

			ListRadioButtonGroup {
				text: qsTrId("foxessmicro_curtail_active_when")
				dataItem.uid: root.settingsPath + "/ActiveWhen"
				optionModel: [
					{ display: qsTrId("foxessmicro_contact_closed"), value: 0 },
					{ display: qsTrId("foxessmicro_contact_open"), value: 1 }
				]
				writeAccessLevel: VenusOS.User_AccessType_Installer
				preferredVisible: root.running && root.on
			}

			ListSpinBox {
				text: qsTrId("foxessmicro_curtail_power")
				caption: qsTrId("foxessmicro_curtail_power_hint")
				dataItem.uid: root.settingsPath + "/Power"
				suffix: "W"
				from: 0
				to: 100000
				stepSize: 50
				writeAccessLevel: VenusOS.User_AccessType_Installer
				preferredVisible: root.running && root.on
			}

			ListText {
				text: qsTrId("foxessmicro_curtail_contact").arg(root.inputNo)
				secondaryText: contact.valid ? (contact.value === 1 ? qsTrId("foxessmicro_contact_closed")
						: qsTrId("foxessmicro_contact_open")) : "--"
				caption: root.genericIO ? "" : qsTrId("foxessmicro_curtail_type_hint")
						.arg(inputType.valid && inputType.value >= 0 && inputType.value < root.typeNames.length
							? root.typeNames[inputType.value] : "--")
				preferredVisible: root.running && root.on
			}

			ListButton {
				text: qsTrId("foxessmicro_curtail_set_generic").arg(root.inputNo)
				secondaryText: qsTrId("foxessmicro_curtail_set")
				writeAccessLevel: VenusOS.User_AccessType_Installer
				preferredVisible: root.running && root.on && inputType.valid && !root.genericIO
				onClicked: setGeneric.setValue(1)
			}
		}
	}

	VeQuickItem { id: stateItem; uid: root.svc + "/Curtail/State" }
	VeQuickItem { id: power; uid: root.svc + "/Curtail/Power" }
	VeQuickItem { id: message; uid: root.svc + "/Curtail/Message" }
	VeQuickItem { id: contact; uid: root.svc + "/Curtail/Contact" }
	VeQuickItem { id: inputType; uid: root.svc + "/Curtail/InputType" }
	VeQuickItem { id: setGeneric; uid: root.svc + "/Curtail/SetGenericIO" }
	VeQuickItem { id: enabledItem; uid: root.settingsPath + "/Enabled" }
	VeQuickItem { id: inputItem; uid: root.settingsPath + "/Input" }
}

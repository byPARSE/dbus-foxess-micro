// FoxESS micro inverter: device page "FoxESS" (PV strings, power limit, links to update and feed-in limit).
// For gui-v2 v1.2.14 .. v1.3.x (Venus OS 3.70 .. 3.8x), gui-v2's internal types
// (the only way there). gui-v2/src/v2 is the same for v1.4.3+ (Victron.GuiPlugins).

import QtQuick
import Victron.VenusOS

DeviceListPluginPage {
	id: root

	readonly property string devUid: root.device ? root.device.serviceUid : ""
	// dbus-foxess-micro sets /Mgmt/ProcessName; other drivers with product id 0xFFFF do not.
	// (The uid itself is no help: "dbus/com.victronenergy...." locally, "mqtt/pvinverter/<n>" remotely.)
	readonly property bool isFox: processName.valid && processName.value === "dbus-foxess-micro"

	// uid of a path on this inverter; empty for other devices
	function pathUid(path) { return isFox ? devUid + path : "" }

	readonly property string settingsUid: BackendConnection.serviceUidForType("settings")

	// "75 % (~600 W)" for a power limit in % of the rated power
	function percentText(pct) {
		return pct + " %" + (maxPower.valid && maxPower.value > 0 ? " (~" + Math.round(maxPower.value * pct / 100) + " W)" : "")
	}

	Component.onCompleted: console.info("FoxESS plugin: device", devUid, "process", processName.value)

	//% "FoxESS"
	title: qsTrId("foxessmicro_pv_strings")

	GradientListView {
		model: VisibleItemModel {
			ListNavigation {
				text: qsTrId("foxessmicro_update_title")
				secondaryText: updIsNewer.valid && updIsNewer.value === 1
						? qsTrId("foxessmicro_update_available_short").arg(updAvailable.value)
						: (updInstalled.valid ? "v" + updInstalled.value : "")
				preferredVisible: root.isFox && updInstalled.valid
				onClicked: Global.pageManager.pushPage("qrc:/FoxESS/FoxESS_Update.qml", {})
			}

			ListNavigation {
				text: qsTrId("foxessmicro_curtail_title")
				secondaryText: !curState.valid ? ""
						: curState.value === 2 ? qsTrId("foxessmicro_curtail_active").arg(curPower.value)
						: curState.value === 1 ? qsTrId("foxessmicro_curtail_standby")
						: curState.value === 3 ? qsTrId("foxessmicro_curtail_no_input")
						: qsTrId("foxessmicro_curtail_off")
				preferredVisible: root.isFox && curState.valid
				onClicked: Global.pageManager.pushPage("qrc:/FoxESS/FoxESS_Curtail.qml", {})
			}

			ListNavigation {
				text: qsTrId("foxessmicro_diag_title")
				secondaryText: diagRemaining.valid ? qsTrId("foxessmicro_diag_on") : qsTrId("foxessmicro_curtail_off")
				preferredVisible: root.isFox && curState.valid
				onClicked: Global.pageManager.pushPage("qrc:/FoxESS/FoxESS_Diag.qml", {})
			}

			ListSpinBox {
				text: qsTrId("foxessmicro_limit_permanent")
				caption: qsTrId("foxessmicro_limit_permanent_hint").arg(limitOriginal.valid
						? root.percentText(limitOriginal.value) : "--")
				dataItem.uid: root.isFox && serial.valid ? root.settingsUid + "/Settings/FoxEssMicro/Inverter/"
						+ String(serial.value).replace(/[^A-Za-z0-9_]/g, "_") + "/PowerLimit" : ""
				suffix: "W"
				from: 0
				to: maxPower.valid && maxPower.value > 0 ? maxPower.value : 100000
				stepSize: 10
				writeAccessLevel: VenusOS.User_AccessType_Installer
				preferredVisible: root.isFox && serial.valid
			}

			ListText {
				text: qsTrId("foxessmicro_power_limit")
				secondaryText: limitPct.valid ? root.percentText(limitPct.value) : "--"
				caption: !limitSupported.valid ? ""
						: limitSupported.value === 0 ? qsTrId("foxessmicro_power_limit_readonly")
						: limitSupported.value === 2 ? qsTrId("foxessmicro_power_limit_experimental") : ""
				preferredVisible: root.isFox && limitPct.valid
			}

			ListText {
				text: processName.valid ? qsTrId("foxessmicro_no_data") : qsTrId("foxessmicro_waiting")
				secondaryText: root.devUid.length > 0 ? root.devUid : qsTrId("foxessmicro_no_device")
				preferredVisible: !root.isFox
			}

			ListQuantity {
				text: CommonWords.pv_power
				unit: VenusOS.Units_Watt
				dataItem.uid: root.pathUid("/Pv/Power")
				preferredVisible: root.isFox
			}

			ListQuantityGroup {
				text: "PV 1"
				preferredVisible: pv1V.valid
				model: QuantityObjectModel {
					QuantityObject { object: pv1V; unit: VenusOS.Units_Volt_DC }
					QuantityObject { object: pv1I; unit: VenusOS.Units_Amp }
					QuantityObject { object: pv1P; unit: VenusOS.Units_Watt }
				}
			}
			ListQuantityGroup {
				text: "PV 2"
				preferredVisible: pv2V.valid
				model: QuantityObjectModel {
					QuantityObject { object: pv2V; unit: VenusOS.Units_Volt_DC }
					QuantityObject { object: pv2I; unit: VenusOS.Units_Amp }
					QuantityObject { object: pv2P; unit: VenusOS.Units_Watt }
				}
			}
			ListQuantityGroup {
				text: "PV 3"
				preferredVisible: pv3V.valid
				model: QuantityObjectModel {
					QuantityObject { object: pv3V; unit: VenusOS.Units_Volt_DC }
					QuantityObject { object: pv3I; unit: VenusOS.Units_Amp }
					QuantityObject { object: pv3P; unit: VenusOS.Units_Watt }
				}
			}
			ListQuantityGroup {
				text: "PV 4"
				preferredVisible: pv4V.valid
				model: QuantityObjectModel {
					QuantityObject { object: pv4V; unit: VenusOS.Units_Volt_DC }
					QuantityObject { object: pv4I; unit: VenusOS.Units_Amp }
					QuantityObject { object: pv4P; unit: VenusOS.Units_Watt }
				}
			}

			ListTemperature {
				text: CommonWords.temperature
				dataItem.uid: root.pathUid("/Temperature")
				preferredVisible: root.isFox && dataItem.valid
			}
		}
	}

	readonly property string updSvc: BackendConnection.serviceUidForType("foxessmicro")
	VeQuickItem { id: updInstalled; uid: root.updSvc + "/Update/Installed" }
	VeQuickItem { id: updAvailable; uid: root.updSvc + "/Update/Available" }
	VeQuickItem { id: updIsNewer; uid: root.updSvc + "/Update/IsNewer" }
	VeQuickItem { id: curState; uid: root.updSvc + "/Curtail/State" }
	VeQuickItem { id: curPower; uid: root.updSvc + "/Curtail/Power" }
	VeQuickItem { id: diagRemaining; uid: root.updSvc + "/Diag/Remaining" }
	VeQuickItem { id: limitPct; uid: root.pathUid("/PowerLimit/Percent") }
	VeQuickItem { id: limitSupported; uid: root.pathUid("/PowerLimit/Supported") }
	VeQuickItem { id: limitOriginal; uid: root.pathUid("/PowerLimit/Original") }
	VeQuickItem { id: serial; uid: root.pathUid("/Serial") }
	VeQuickItem { id: maxPower; uid: root.pathUid("/Ac/MaxPower") }
	VeQuickItem { id: processName; uid: root.devUid.length > 0 ? root.devUid + "/Mgmt/ProcessName" : "" }
	VeQuickItem { id: pv1V; uid: root.pathUid("/Pv/0/V") }
	VeQuickItem { id: pv1I; uid: root.pathUid("/Pv/0/I") }
	VeQuickItem { id: pv1P; uid: root.pathUid("/Pv/0/P") }
	VeQuickItem { id: pv2V; uid: root.pathUid("/Pv/1/V") }
	VeQuickItem { id: pv2I; uid: root.pathUid("/Pv/1/I") }
	VeQuickItem { id: pv2P; uid: root.pathUid("/Pv/1/P") }
	VeQuickItem { id: pv3V; uid: root.pathUid("/Pv/2/V") }
	VeQuickItem { id: pv3I; uid: root.pathUid("/Pv/2/I") }
	VeQuickItem { id: pv3P; uid: root.pathUid("/Pv/2/P") }
	VeQuickItem { id: pv4V; uid: root.pathUid("/Pv/3/V") }
	VeQuickItem { id: pv4I; uid: root.pathUid("/Pv/3/I") }
	VeQuickItem { id: pv4P; uid: root.pathUid("/Pv/3/P") }
}

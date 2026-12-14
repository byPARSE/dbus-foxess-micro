// FoxESS micro inverter: device page "FoxESS" (PV strings, power limit, links to update and feed-in limit).
// For gui-v2 v1.4.3+ (Venus OS 3.90+), stable plugin API Victron.GuiPlugins.
import QtQuick
import Victron.GuiPlugins

PluginDevicePage {
	id: root

	// dbus-foxess-micro sets /Mgmt/ProcessName; other drivers with product id 0xFFFF do not.
	readonly property bool isFox: processName.dataItem.valid && processName.dataItem.value === "dbus-foxess-micro"

	// uid of a path on this inverter; empty for other devices
	function pathUid(path) { return isFox ? serviceUid + path : "" }

	// "75 % (~600 W)" for a power limit in % of the rated power
	function percentText(pct) {
		const max = maxPower.dataItem.valid ? maxPower.dataItem.value : 0
		return pct + " %" + (max > 0 ? " (~" + Math.round(max * pct / 100) + " W)" : "")
	}

	//% "FoxESS"
	title: qsTrId("foxessmicro_pv_strings")

	PluginItemListView {
		PluginListNavigation {
			text: qsTrId("foxessmicro_update_title")
			secondaryText: updIsNewer.dataItem.valid && updIsNewer.dataItem.value === 1
					? qsTrId("foxessmicro_update_available_short").arg(updAvailable.dataItem.value)
					: (updInstalled.dataItem.valid ? "v" + updInstalled.dataItem.value : "")
			pageUrl: Qt.resolvedUrl("FoxESS_Update.qml")
			preferredVisible: root.isFox && updInstalled.dataItem.valid
		}

		PluginListNavigation {
			text: qsTrId("foxessmicro_curtail_title")
			secondaryText: !curState.dataItem.valid ? ""
					: curState.dataItem.value === 2 ? qsTrId("foxessmicro_curtail_active").arg(curPower.dataItem.value)
					: curState.dataItem.value === 1 ? qsTrId("foxessmicro_curtail_standby")
					: curState.dataItem.value === 3 ? qsTrId("foxessmicro_curtail_no_input")
					: qsTrId("foxessmicro_curtail_off")
			pageUrl: Qt.resolvedUrl("FoxESS_Curtail.qml")
			preferredVisible: root.isFox && curState.dataItem.valid
		}

		PluginListNavigation {
			text: qsTrId("foxessmicro_diag_title")
			secondaryText: diagRemaining.dataItem.valid ? qsTrId("foxessmicro_diag_on") : qsTrId("foxessmicro_curtail_off")
			pageUrl: Qt.resolvedUrl("FoxESS_Diag.qml")
			preferredVisible: root.isFox && curState.dataItem.valid
		}

		PluginListSpinBox {
			text: qsTrId("foxessmicro_limit_permanent")
			caption: qsTrId("foxessmicro_limit_permanent_hint").arg(limitOriginal.dataItem.valid
					? root.percentText(limitOriginal.dataItem.value) : "--")
			dataItem.serviceType: "settings"
			dataItem.path: root.isFox && serial.dataItem.valid ? "/Settings/FoxEssMicro/Inverter/"
					+ String(serial.dataItem.value).replace(/[^A-Za-z0-9_]/g, "_") + "/PowerLimit" : ""
			suffix: "W"
			from: 0
			to: maxPower.dataItem.valid && maxPower.dataItem.value > 0 ? maxPower.dataItem.value : 100000
			stepSize: 10
			writeAccessLevel: PluginAccessLevel.Installer
			preferredVisible: root.isFox && serial.dataItem.valid
		}

		PluginListText {
			id: limitPct
			text: qsTrId("foxessmicro_power_limit")
			dataItem.uid: root.pathUid("/PowerLimit/Percent")
			secondaryText: dataItem.valid ? root.percentText(dataItem.value) : "--"
			caption: !limitSupported.dataItem.valid ? ""
					: limitSupported.dataItem.value === 0 ? qsTrId("foxessmicro_power_limit_readonly")
					: limitSupported.dataItem.value === 2 ? qsTrId("foxessmicro_power_limit_experimental") : ""
			preferredVisible: root.isFox && dataItem.valid
		}

		PluginListText {
			id: processName
			text: processName.dataItem.valid ? qsTrId("foxessmicro_no_data") : qsTrId("foxessmicro_waiting")
			secondaryText: root.serviceUid.length > 0 ? root.serviceUid : qsTrId("foxessmicro_no_device")
			dataItem.uid: root.serviceUid.length > 0 ? root.serviceUid + "/Mgmt/ProcessName" : ""
			preferredVisible: !root.isFox
		}

		PluginListQuantity {
			text: PluginWords.power_watts
			unit: PluginUnit.Watt
			dataItem.uid: root.pathUid("/Pv/Power")
			preferredVisible: root.isFox
		}

		PluginListSetting {
			text: "PV 1"
			preferredVisible: root.isFox && pv1V.dataItem.valid

			Row {
				spacing: 24

				PluginQuantityLabel {
					id: pv1V
					unit: PluginUnit.Volt_DC
					dataItem.uid: root.pathUid("/Pv/0/V")
				}
				PluginQuantityLabel {
					unit: PluginUnit.Amp
					dataItem.uid: root.pathUid("/Pv/0/I")
				}
				PluginQuantityLabel {
					unit: PluginUnit.Watt
					dataItem.uid: root.pathUid("/Pv/0/P")
				}
			}
		}

		PluginListSetting {
			text: "PV 2"
			preferredVisible: root.isFox && pv2V.dataItem.valid

			Row {
				spacing: 24

				PluginQuantityLabel {
					id: pv2V
					unit: PluginUnit.Volt_DC
					dataItem.uid: root.pathUid("/Pv/1/V")
				}
				PluginQuantityLabel {
					unit: PluginUnit.Amp
					dataItem.uid: root.pathUid("/Pv/1/I")
				}
				PluginQuantityLabel {
					unit: PluginUnit.Watt
					dataItem.uid: root.pathUid("/Pv/1/P")
				}
			}
		}

		PluginListSetting {
			text: "PV 3"
			preferredVisible: root.isFox && pv3V.dataItem.valid

			Row {
				spacing: 24

				PluginQuantityLabel {
					id: pv3V
					unit: PluginUnit.Volt_DC
					dataItem.uid: root.pathUid("/Pv/2/V")
				}
				PluginQuantityLabel {
					unit: PluginUnit.Amp
					dataItem.uid: root.pathUid("/Pv/2/I")
				}
				PluginQuantityLabel {
					unit: PluginUnit.Watt
					dataItem.uid: root.pathUid("/Pv/2/P")
				}
			}
		}

		PluginListSetting {
			text: "PV 4"
			preferredVisible: root.isFox && pv4V.dataItem.valid

			Row {
				spacing: 24

				PluginQuantityLabel {
					id: pv4V
					unit: PluginUnit.Volt_DC
					dataItem.uid: root.pathUid("/Pv/3/V")
				}
				PluginQuantityLabel {
					unit: PluginUnit.Amp
					dataItem.uid: root.pathUid("/Pv/3/I")
				}
				PluginQuantityLabel {
					unit: PluginUnit.Watt
					dataItem.uid: root.pathUid("/Pv/3/P")
				}
			}
		}

		PluginListTemperature {
			text: PluginWords.temperature
			dataItem.uid: root.pathUid("/Temperature")
			preferredVisible: root.isFox && dataItem.valid
		}

		// update service values, not shown
		PluginListText {
			id: updInstalled
			dataItem.serviceType: "foxessmicro"
			dataItem.path: "/Update/Installed"
			preferredVisible: false
		}
		PluginListText {
			id: updAvailable
			dataItem.serviceType: "foxessmicro"
			dataItem.path: "/Update/Available"
			preferredVisible: false
		}
		PluginListText {
			id: updIsNewer
			dataItem.serviceType: "foxessmicro"
			dataItem.path: "/Update/IsNewer"
			preferredVisible: false
		}
		PluginListText { id: curState; dataItem.serviceType: "foxessmicro"; dataItem.path: "/Curtail/State"; preferredVisible: false }
		PluginListText { id: curPower; dataItem.serviceType: "foxessmicro"; dataItem.path: "/Curtail/Power"; preferredVisible: false }
		PluginListText { id: diagRemaining; dataItem.serviceType: "foxessmicro"; dataItem.path: "/Diag/Remaining"; preferredVisible: false }
		PluginListText { id: limitSupported; dataItem.uid: root.pathUid("/PowerLimit/Supported"); preferredVisible: false }
		PluginListText { id: limitOriginal; dataItem.uid: root.pathUid("/PowerLimit/Original"); preferredVisible: false }
		PluginListText { id: serial; dataItem.uid: root.pathUid("/Serial"); preferredVisible: false }
		PluginListText { id: maxPower; dataItem.uid: root.pathUid("/Ac/MaxPower"); preferredVisible: false }
	}
}

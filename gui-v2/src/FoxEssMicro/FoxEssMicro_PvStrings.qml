// FoxESS micro inverter: values of each PV input (string).
// For gui-v2 v1.4.3+ (Venus OS 3.90+), stable plugin API Victron.GuiPlugins.
import QtQuick
import Victron.GuiPlugins

PluginDevicePage {
	id: root

	readonly property bool isFox: serviceUid.indexOf("pvinverter.foxess_") >= 0

	// uid of a path on this inverter; empty for other devices (shared product id 0xFFFF)
	function pathUid(path) { return isFox ? serviceUid + path : "" }

	title: "PV strings"

	PluginItemListView {
		PluginListText {
			text: "No FoxESS string data for this device."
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
			text: "PV 2"
			preferredVisible: root.isFox && pv2V.dataItem.valid

			Row {
				spacing: 24

				PluginQuantityLabel {
					id: pv2V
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
			text: "PV 3"
			preferredVisible: root.isFox && pv3V.dataItem.valid

			Row {
				spacing: 24

				PluginQuantityLabel {
					id: pv3V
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

		PluginListSetting {
			text: "PV 4"
			preferredVisible: root.isFox && pv4V.dataItem.valid

			Row {
				spacing: 24

				PluginQuantityLabel {
					id: pv4V
					unit: PluginUnit.Volt_DC
					dataItem.uid: root.pathUid("/Pv/4/V")
				}
				PluginQuantityLabel {
					unit: PluginUnit.Amp
					dataItem.uid: root.pathUid("/Pv/4/I")
				}
				PluginQuantityLabel {
					unit: PluginUnit.Watt
					dataItem.uid: root.pathUid("/Pv/4/P")
				}
			}
		}

		PluginListTemperature {
			text: PluginWords.temperature
			dataItem.uid: root.pathUid("/Temperature")
			preferredVisible: root.isFox && dataItem.valid
		}
	}
}

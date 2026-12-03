// FoxESS micro inverter: values of each PV input (string).
// For gui-v2 v1.2.14 .. v1.3.x (Venus OS 3.70 .. 3.8x). Uses gui-v2's internal
// types (the only way on these versions). From gui-v2 v1.4 on, the plugin
// FoxEssMicro (Victron.GuiPlugins) is used instead.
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

	Component.onCompleted: console.info("FoxEssMicroV1: device", devUid, "process", processName.value)

	//% "PV strings"
	title: qsTrId("foxessmicro_pv_strings")

	GradientListView {
		model: VisibleItemModel {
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

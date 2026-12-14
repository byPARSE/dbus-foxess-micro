// dbus-foxess-micro: diagnose log (foxess/diag.py).
// For gui-v2 v1.4.3+ (Venus OS 3.90+), stable plugin API Victron.GuiPlugins.
import QtQuick
import Victron.GuiPlugins

PluginPage {
	id: root

	readonly property bool running: summary.dataItem.valid
	readonly property bool hasMedia: media.dataItem.valid && media.dataItem.value !== ""

	//% "Diagnose"
	title: qsTrId("foxessmicro_diag_title")

	PluginItemListView {
		PluginListText {
			text: qsTrId("foxessmicro_not_running")
			preferredVisible: !root.running
		}

		PluginListSwitch {
			text: qsTrId("foxessmicro_diag_enable")
			secondaryText: remaining.dataItem.valid ? qsTrId("foxessmicro_diag_remaining")
					.arg(Math.floor(remaining.dataItem.value / 60)).arg(remaining.dataItem.value % 60) : ""
			caption: qsTrId("foxessmicro_diag_enable_hint")
			dataItem.serviceType: "settings"
			dataItem.path: "/Settings/FoxEssMicro/Diagnose"
			writeAccessLevel: PluginAccessLevel.Installer
			preferredVisible: root.running
		}

		PluginListButton {
			text: qsTrId("foxessmicro_diag_export")
			secondaryText: root.hasMedia ? qsTrId("foxessmicro_diag_save") : qsTrId("foxessmicro_diag_no_media")
			caption: exportMessage.dataItem.valid && exportMessage.dataItem.value !== "" ? exportMessage.dataItem.value
					: qsTrId("foxessmicro_diag_export_hint")
			writeAccessLevel: PluginAccessLevel.Installer
			preferredVisible: root.running
			onClicked: exportCmd.dataItem.setValue(1)
		}

		PluginListText {
			id: summary
			text: qsTrId("foxessmicro_diag_summary")
			dataItem.serviceType: "foxessmicro"
			dataItem.path: "/Diag/Summary"
			caption: dataItem.valid ? dataItem.value : ""
			preferredVisible: root.running
		}

		PluginListText {
			id: lines
			text: qsTrId("foxessmicro_diag_lines")
			dataItem.serviceType: "foxessmicro"
			dataItem.path: "/Diag/Lines"
			caption: dataItem.valid && dataItem.value !== "" ? dataItem.value : qsTrId("foxessmicro_diag_no_lines")
			preferredVisible: root.running
		}

		// values only, not shown
		PluginListText { id: remaining; dataItem.serviceType: "foxessmicro"; dataItem.path: "/Diag/Remaining"; preferredVisible: false }
		PluginListText { id: media; dataItem.serviceType: "foxessmicro"; dataItem.path: "/Diag/Media"; preferredVisible: false }
		PluginListText { id: exportMessage; dataItem.serviceType: "foxessmicro"; dataItem.path: "/Diag/ExportMessage"; preferredVisible: false }
		PluginListText { id: exportCmd; dataItem.serviceType: "foxessmicro"; dataItem.path: "/Diag/Export"; preferredVisible: false }
	}
}

// dbus-foxess-micro: diagnose log (foxess/diag.py).
// For gui-v2 v1.2.14 .. v1.3.x (Venus OS 3.70 .. 3.8x), gui-v2's internal types.
import QtQuick
import Victron.VenusOS

Page {
	id: root

	readonly property string svc: BackendConnection.serviceUidForType("foxessmicro")
	readonly property bool running: summary.valid
	readonly property bool hasMedia: media.valid && media.value !== ""

	//% "Diagnose"
	title: qsTrId("foxessmicro_diag_title")

	GradientListView {
		model: VisibleItemModel {
			ListText {
				text: qsTrId("foxessmicro_not_running")
				preferredVisible: !root.running
			}

			ListSwitch {
				text: qsTrId("foxessmicro_diag_enable")
				secondaryText: remaining.valid ? qsTrId("foxessmicro_diag_remaining")
						.arg(Math.floor(remaining.value / 60)).arg(remaining.value % 60) : ""
				caption: qsTrId("foxessmicro_diag_enable_hint")
				dataItem.uid: BackendConnection.serviceUidForType("settings") + "/Settings/FoxEssMicro/Diagnose"
				writeAccessLevel: VenusOS.User_AccessType_Installer
				preferredVisible: root.running
			}

			ListButton {
				text: qsTrId("foxessmicro_diag_export")
				secondaryText: root.hasMedia ? qsTrId("foxessmicro_diag_save") : qsTrId("foxessmicro_diag_no_media")
				caption: exportMessage.valid && exportMessage.value !== "" ? exportMessage.value
						: qsTrId("foxessmicro_diag_export_hint")
				writeAccessLevel: VenusOS.User_AccessType_Installer
				preferredVisible: root.running
				onClicked: exportCmd.setValue(1)
			}

			ListText {
				text: qsTrId("foxessmicro_diag_summary")
				caption: summary.valid ? summary.value : ""
				preferredVisible: root.running
			}

			ListText {
				text: qsTrId("foxessmicro_diag_lines")
				caption: lines.valid && lines.value !== "" ? lines.value : qsTrId("foxessmicro_diag_no_lines")
				preferredVisible: root.running
			}
		}
	}

	VeQuickItem { id: remaining; uid: root.svc + "/Diag/Remaining" }
	VeQuickItem { id: summary; uid: root.svc + "/Diag/Summary" }
	VeQuickItem { id: lines; uid: root.svc + "/Diag/Lines" }
	VeQuickItem { id: media; uid: root.svc + "/Diag/Media" }
	VeQuickItem { id: exportMessage; uid: root.svc + "/Diag/ExportMessage" }
	VeQuickItem { id: exportCmd; uid: root.svc + "/Diag/Export" }
}

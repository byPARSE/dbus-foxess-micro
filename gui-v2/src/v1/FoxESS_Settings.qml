// dbus-foxess-micro: Settings -> Integrations -> UI plugins -> FoxESS.
// For gui-v2 v1.2.14 .. v1.3.x (Venus OS 3.70 .. 3.8x), gui-v2's internal types.
import QtQuick
import Victron.VenusOS

Page {
	id: root

	readonly property string svc: BackendConnection.serviceUidForType("foxessmicro")

	title: "FoxESS"

	GradientListView {
		model: VisibleItemModel {
			ListText {
				text: qsTrId("foxessmicro_not_running")
				preferredVisible: !updInstalled.valid
			}

			ListNavigation {
				text: qsTrId("foxessmicro_update_title")
				secondaryText: updIsNewer.valid && updIsNewer.value === 1
						? qsTrId("foxessmicro_update_available_short").arg(updAvailable.value)
						: (updInstalled.valid ? "v" + updInstalled.value : "")
				onClicked: Global.pageManager.pushPage("qrc:/FoxESS/FoxESS_Update.qml", {})
			}

			ListNavigation {
				text: qsTrId("foxessmicro_curtail_title")
				secondaryText: !curState.valid ? ""
						: curState.value === 2 ? qsTrId("foxessmicro_curtail_active").arg(curPower.value)
						: curState.value === 1 ? qsTrId("foxessmicro_curtail_standby")
						: curState.value === 3 ? qsTrId("foxessmicro_curtail_no_input")
						: qsTrId("foxessmicro_curtail_off")
				preferredVisible: curState.valid
				onClicked: Global.pageManager.pushPage("qrc:/FoxESS/FoxESS_Curtail.qml", {})
			}

			ListNavigation {
				text: qsTrId("foxessmicro_diag_title")
				secondaryText: diagRemaining.valid ? qsTrId("foxessmicro_diag_on") : qsTrId("foxessmicro_curtail_off")
				preferredVisible: curState.valid
				onClicked: Global.pageManager.pushPage("qrc:/FoxESS/FoxESS_Diag.qml", {})
			}

			ListSwitch {
				text: qsTrId("foxessmicro_untested")
				caption: qsTrId("foxessmicro_untested_hint")
				dataItem.uid: BackendConnection.serviceUidForType("settings") + "/Settings/FoxEssMicro/PowerLimitUntested"
				writeAccessLevel: VenusOS.User_AccessType_Installer
				preferredVisible: curState.valid
			}
		}
	}

	VeQuickItem { id: updInstalled; uid: root.svc + "/Update/Installed" }
	VeQuickItem { id: updAvailable; uid: root.svc + "/Update/Available" }
	VeQuickItem { id: updIsNewer; uid: root.svc + "/Update/IsNewer" }
	VeQuickItem { id: curState; uid: root.svc + "/Curtail/State" }
	VeQuickItem { id: curPower; uid: root.svc + "/Curtail/Power" }
	VeQuickItem { id: diagRemaining; uid: root.svc + "/Diag/Remaining" }
}

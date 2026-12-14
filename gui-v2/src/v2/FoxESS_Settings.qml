// dbus-foxess-micro: Settings -> Integrations -> UI plugins -> FoxESS.
// For gui-v2 v1.4.3+ (Venus OS 3.90+), stable plugin API Victron.GuiPlugins.
import QtQuick
import Victron.GuiPlugins

PluginPage {
	id: root

	title: "FoxESS"

	PluginItemListView {
		PluginListText {
			text: qsTrId("foxessmicro_not_running")
			preferredVisible: !updInstalled.dataItem.valid
		}

		PluginListNavigation {
			text: qsTrId("foxessmicro_update_title")
			secondaryText: updIsNewer.dataItem.valid && updIsNewer.dataItem.value === 1
					? qsTrId("foxessmicro_update_available_short").arg(updAvailable.dataItem.value)
					: (updInstalled.dataItem.valid ? "v" + updInstalled.dataItem.value : "")
			pageUrl: Qt.resolvedUrl("FoxESS_Update.qml")
		}

		PluginListNavigation {
			text: qsTrId("foxessmicro_curtail_title")
			secondaryText: !curState.dataItem.valid ? ""
					: curState.dataItem.value === 2 ? qsTrId("foxessmicro_curtail_active").arg(curPower.dataItem.value)
					: curState.dataItem.value === 1 ? qsTrId("foxessmicro_curtail_standby")
					: curState.dataItem.value === 3 ? qsTrId("foxessmicro_curtail_no_input")
					: qsTrId("foxessmicro_curtail_off")
			pageUrl: Qt.resolvedUrl("FoxESS_Curtail.qml")
			preferredVisible: curState.dataItem.valid
		}

		PluginListNavigation {
			text: qsTrId("foxessmicro_diag_title")
			secondaryText: diagRemaining.dataItem.valid ? qsTrId("foxessmicro_diag_on") : qsTrId("foxessmicro_curtail_off")
			pageUrl: Qt.resolvedUrl("FoxESS_Diag.qml")
			preferredVisible: curState.dataItem.valid
		}

		PluginListSwitch {
			text: qsTrId("foxessmicro_untested")
			caption: qsTrId("foxessmicro_untested_hint")
			dataItem.serviceType: "settings"
			dataItem.path: "/Settings/FoxEssMicro/PowerLimitUntested"
			writeAccessLevel: PluginAccessLevel.Installer
			preferredVisible: curState.dataItem.valid
		}

		// values only, not shown
		PluginListText { id: updInstalled; dataItem.serviceType: "foxessmicro"; dataItem.path: "/Update/Installed"; preferredVisible: false }
		PluginListText { id: updAvailable; dataItem.serviceType: "foxessmicro"; dataItem.path: "/Update/Available"; preferredVisible: false }
		PluginListText { id: updIsNewer; dataItem.serviceType: "foxessmicro"; dataItem.path: "/Update/IsNewer"; preferredVisible: false }
		PluginListText { id: curState; dataItem.serviceType: "foxessmicro"; dataItem.path: "/Curtail/State"; preferredVisible: false }
		PluginListText { id: curPower; dataItem.serviceType: "foxessmicro"; dataItem.path: "/Curtail/Power"; preferredVisible: false }
		PluginListText { id: diagRemaining; dataItem.serviceType: "foxessmicro"; dataItem.path: "/Diag/Remaining"; preferredVisible: false }
	}
}

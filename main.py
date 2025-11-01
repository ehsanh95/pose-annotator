import sys
from PyQt5.QtWidgets import QApplication
from config.project_config import ProjectConfigWindow
from pose_annotator.annotator_gui import PoseAnnotator

class AnnotatorApp:
    def __init__(self):
        self.app = QApplication(sys.argv)
        self.annotator = None

        self.config_window = ProjectConfigWindow(on_start_callback=self.start_annotator)
        self.config_window.show()

    def start_annotator(self, config):
        self.annotator = PoseAnnotator(config)
        self.annotator.showMaximized()

    def run(self):
        sys.exit(self.app.exec_())

if __name__ == '__main__':
    AnnotatorApp().run()

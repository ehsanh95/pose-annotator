import os
from PyQt5.QtWidgets import (
    QWidget, QLabel, QLineEdit, QPushButton, QVBoxLayout, QHBoxLayout,
    QFileDialog, QListWidget, QMessageBox
)

class ProjectConfigWindow(QWidget):
    def __init__(self, on_start_callback):
        super().__init__()
        self.setWindowTitle("Project Settings")
        self.on_start_callback = on_start_callback

        self.image_folder = ""
        self.keypoints = []
        self.classes = []

        layout = QVBoxLayout()

        # Image folder selection
        self.image_label = QLabel("Image Folder: Not selected")
        self.browse_button = QPushButton("Select Image Folder")
        self.browse_button.clicked.connect(self.select_image_folder)
        layout.addWidget(self.image_label)
        layout.addWidget(self.browse_button)

        # Keypoints input
        layout.addWidget(QLabel("Keypoints:"))
        self.keypoint_input = QLineEdit()
        self.keypoint_list = QListWidget()
        self.add_kp_btn = QPushButton("Add Keypoint")
        self.add_kp_btn.clicked.connect(self.add_keypoint)
        layout.addWidget(self.keypoint_input)
        layout.addWidget(self.add_kp_btn)
        layout.addWidget(self.keypoint_list)

        # Classes input
        layout.addWidget(QLabel("Classes:"))
        self.class_input = QLineEdit()
        self.class_list = QListWidget()
        self.add_cls_btn = QPushButton("Add Class")
        self.add_cls_btn.clicked.connect(self.add_class)
        layout.addWidget(self.class_input)
        layout.addWidget(self.add_cls_btn)
        layout.addWidget(self.class_list)

        # Start project button
        self.start_button = QPushButton("شروع پروژه")
        self.start_button.clicked.connect(self.start_project)
        layout.addWidget(self.start_button)

        self.setLayout(layout)

    def select_image_folder(self):
        folder = QFileDialog.getExistingDirectory(self, "Select Image Folder")
        if folder:
            self.image_folder = folder
            self.image_label.setText(f"Image Folder: {folder}")

    def add_keypoint(self):
        text = self.keypoint_input.text().strip()
        if text:
            self.keypoints.append(text)
            self.keypoint_list.addItem(text)
            self.keypoint_input.clear()

    def add_class(self):
        text = self.class_input.text().strip()
        if text:
            self.classes.append(text)
            self.class_list.addItem(text)
            self.class_input.clear()

    def start_project(self):
        if not self.image_folder or not self.keypoints or not self.classes:
            QMessageBox.warning(self, "Missing Info", "Please select folder and enter both keypoints and classes.")
            return

        save_folder = os.path.join(self.image_folder, "labels")
        os.makedirs(save_folder, exist_ok=True)

        config = {
            "image_folder": self.image_folder,
            "save_folder": save_folder,
            "keypoints": self.keypoints,
            "classes": self.classes
        }
        self.on_start_callback(config)
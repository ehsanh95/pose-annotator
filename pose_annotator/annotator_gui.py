import os
import json
from PyQt5.QtWidgets import QApplication, QLabel, QMainWindow, QMessageBox, QSizePolicy
from PyQt5.QtGui import QPixmap, QImage
from PyQt5.QtCore import Qt, QPoint, QRect, QTimer
import cv2

class PoseAnnotator(QMainWindow):
    """
    Stable-drag version:
    - Freezes scale/offset at mouse-down so image resizes won't skew drag coords
    - Redraws on resize; initial window size set for consistent first paint
    """

    def __init__(self, config):
        super().__init__()
        self.setWindowTitle("Pose Annotator - Multi-Class Support")
        self.resize(1280, 800)  # stabilize initial layout to avoid first-draw jump

        # --- Project config ---
        self.image_folder = config["image_folder"]
        self.save_folder  = config["save_folder"]
        self.keypoint_names = list(config["keypoints"])  # e.g. ["Head","Shoulder",...]
        self.classes = list(config["classes"])           # e.g. ["cow1","cow2","cow3","other"]
        self.expected_boxes = len(self.classes)

        # --- UI image holder ---
        self.image_label = QLabel()
        self.image_label.setAlignment(Qt.AlignCenter)
        self.image_label.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.setCentralWidget(self.image_label)

        # --- Dataset ---
        self.image_paths = [
            os.path.join(self.image_folder, f)
            for f in os.listdir(self.image_folder)
            if f.lower().endswith((".jpg",".jpeg",".png",".bmp"))
        ]
        self.image_paths.sort()
        self.current_index = 0
        self.current_image = None

        # --- State ---
        self.mode = 'bbox'  # 'bbox' | 'select_box' | 'keypoints'
        self.annotations = []  # list of {class: str, bbox: [x,y,w,h], keypoints: [[x,y,v], ...]}
        self.active_annotation = None  # index in annotations for keypoints
        self.current_keypoint_index = 0

        # --- Mouse drawing for bbox ---
        self.drawing_box = False
        self.start_point = QPoint()
        self.end_point   = QPoint()

        # --- Display scaling bookkeeping ---
        self.display_scale = 1.0
        self.offset_x = 0
        self.offset_y = 0
        # Freeze values during a drag to avoid jumps
        self.drag_scale = None
        self.drag_offset_x = None
        self.drag_offset_y = None

        # --- Helper text (top-left overlay) ---
        self.overlay_text_lines = []

        # --- Colors ---
        self.box_palette = [
            (255, 0, 0), (0, 255, 0), (0, 140, 255), (255, 255, 0),
            (255, 0, 255), (0, 255, 255), (180, 105, 255)
        ]
        self.kp_palette = [
            (0, 255, 0), (0, 200, 255), (255, 160, 0), (255, 0, 120),
            (150, 0, 255), (80, 180, 0), (0, 120, 255), (255, 80, 0)
        ]

        # --- Init ---
        self._ensure_save_dir()
        self._load_current_image()
        QTimer.singleShot(0, self._redraw)  # ensure redraw after first show

    # ================= Core helpers =================
    def _ensure_save_dir(self):
        os.makedirs(self.save_folder, exist_ok=True)

    def _load_current_image(self):
        if not self.image_paths:
            self.current_image = None
            self.image_label.setText("No images found in folder")
            return
        self.current_image_path = self.image_paths[self.current_index]
        self.current_image = cv2.imread(self.current_image_path)
        self.annotations = []
        self.mode = 'bbox'
        self.active_annotation = None
        self.current_keypoint_index = 0
        self.overlay_text_lines = ["Draw bounding boxes ({} total)".format(self.expected_boxes)]
        self._redraw()

    def _redraw(self):
        if self.current_image is None:
            return

        img = self.current_image.copy()

        # Draw finalized boxes & their keypoints
        for idx, ann in enumerate(self.annotations):
            x, y, w, h = map(int, ann['bbox'])
            color = self._class_color(ann['class'])
            cv2.rectangle(img, (x, y), (x+w, y+h), color, 2)
            cv2.putText(img, ann['class'], (x, max(15, y-8)), cv2.FONT_HERSHEY_SIMPLEX, 0.6, color, 2)

            for i, kp in enumerate(ann.get('keypoints', [])):
                xk, yk, vk = kp
                if vk > 0:
                    kcol = self.kp_palette[i % len(self.kp_palette)]
                    cv2.circle(img, (int(xk), int(yk)), 5, kcol, -1)
                    name = self.keypoint_names[i] if i < len(self.keypoint_names) else f"kp{i}"
                    cv2.putText(img, name, (int(xk)+6, int(yk)-6), cv2.FONT_HERSHEY_SIMPLEX, 0.5, kcol, 1)

        # Live box while dragging (before class assignment)
        if self.drawing_box:
            pt1 = (self.start_point.x(), self.start_point.y())
            pt2 = (self.end_point.x(),   self.end_point.y())
            cv2.rectangle(img, pt1, pt2, (200, 200, 0), 1)

        # Draw overlay helper text (top-left of image)
        y0 = 24
        for line in self.overlay_text_lines:
            cv2.putText(img, line, (10, y0), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (30, 180, 255), 2)
            y0 += 24

        # Convert to QImage → QLabel (with aspect-preserving scaling)
        h, w = img.shape[:2]
        qimg = QImage(img.data, w, h, 3*w, QImage.Format_BGR888)
        label_size = self.image_label.size()
        scaled = qimg.scaled(label_size, Qt.KeepAspectRatio, Qt.SmoothTransformation)
        self.image_label.setPixmap(QPixmap.fromImage(scaled))

        # Update scaling bookkeeping (only if not frozen for an active drag)
        if not self.drawing_box:
            self.display_scale = scaled.width() / w if w > 0 else 1.0
            self.offset_x = (label_size.width()  - scaled.width())  // 2
            self.offset_y = (label_size.height() - scaled.height()) // 2

    def _class_color(self, cls_name):
        try:
            idx = self.classes.index(cls_name)
        except ValueError:
            idx = 0
        return self.box_palette[idx % len(self.box_palette)]

    def _map_to_image(self, global_pos, freeze=False):
        # map from global cursor → QLabel local → image coords, then clamp
        local = self.image_label.mapFromGlobal(global_pos)
        if freeze and self.drag_scale is not None:
            scale = self.drag_scale
            offx  = self.drag_offset_x
            offy  = self.drag_offset_y
        else:
            scale = self.display_scale
            offx  = self.offset_x
            offy  = self.offset_y
        x = int((local.x() - offx) / scale)
        y = int((local.y() - offy) / scale)
        if self.current_image is not None:
            h, w = self.current_image.shape[:2]
            x = max(0, min(w-1, x))
            y = max(0, min(h-1, y))
        return x, y

    # ================= Events =================
    def resizeEvent(self, event):
        super().resizeEvent(event)
        # Redraw on resize; if currently dragging, do NOT update display_scale/offset until redraw after release
        self._redraw()

    def mousePressEvent(self, event):
        if event.button() != Qt.LeftButton or self.current_image is None:
            return

        if self.mode == 'keypoints' and self.active_annotation is not None:
            # Place next keypoint
            x, y = self._map_to_image(event.globalPos())
            v = self._ask_visibility()
            if v is None:
                return
            kp_list = self.annotations[self.active_annotation].setdefault('keypoints', [])
            kp_list.append([x, y, v])
            self.current_keypoint_index += 1

            if self.current_keypoint_index >= len(self.keypoint_names):
                self.statusBar().showMessage("Annotation complete for {}".format(self.annotations[self.active_annotation]['class']))
                self.overlay_text_lines = ["Keypoints complete for {}".format(self.annotations[self.active_annotation]['class'])]
                self.active_annotation = None
                self.mode = 'select_box'
                self._save_current_json()
            else:
                next_kp = self.keypoint_names[self.current_keypoint_index]
                self.statusBar().showMessage(f"Click on: {next_kp}")
                self.overlay_text_lines = [
                    "Annotating: {}".format(self.annotations[self.active_annotation]['class']),
                    f"Click on: {next_kp}"
                ]
            self._redraw()
            return

        # BBox drawing stage
        if self.mode == 'bbox':
            # Freeze current scale/offset at the moment drag starts
            self.drag_scale    = self.display_scale
            self.drag_offset_x = self.offset_x
            self.drag_offset_y = self.offset_y

            x, y = self._map_to_image(event.globalPos(), freeze=True)
            self.start_point = QPoint(x, y)
            self.end_point   = QPoint(x, y)
            self.drawing_box = True
            self._redraw()

    def mouseMoveEvent(self, event):
        if self.drawing_box and self.current_image is not None:
            x, y = self._map_to_image(event.globalPos(), freeze=True)
            self.end_point = QPoint(x, y)
            self._redraw()

    def mouseReleaseEvent(self, event):
        if event.button() != Qt.LeftButton or not self.drawing_box:
            return
        self.drawing_box = False

        # finalize rect using frozen mapping
        rect = QRect(self.start_point, self.end_point).normalized()
        bbox = [rect.x(), rect.y(), rect.width(), rect.height()]

        # Clear frozen mapping
        self.drag_scale = self.drag_offset_x = self.drag_offset_y = None

        cls = self._ask_class()
        if cls is None:
            self._redraw()
            return

        self.annotations.append({
            'class': cls,
            'bbox':  bbox,
            'keypoints': []
        })

        if len(self.annotations) >= self.expected_boxes:
            self.mode = 'select_box'
            self.statusBar().showMessage("All objects selected. Double-click a box to annotate keypoints.")
            self.overlay_text_lines = ["All objects selected","Double-click a box to annotate keypoints"]
        else:
            remaining = self.expected_boxes - len(self.annotations)
            self.overlay_text_lines = [f"Draw bounding boxes ({remaining} remaining)"]

        self._redraw()

    def mouseDoubleClickEvent(self, event):
        if self.mode != 'select_box' or self.current_image is None:
            return
        x, y = self._map_to_image(event.globalPos())
        hit = None
        for idx, ann in enumerate(self.annotations):
            ax, ay, aw, ah = ann['bbox']
            if ax <= x <= ax+aw and ay <= y <= ay+ah:
                hit = idx
                break
        if hit is None:
            return
        self.active_annotation = hit
        self.current_keypoint_index = 0
        self.mode = 'keypoints'
        first_kp = self.keypoint_names[0] if self.keypoint_names else 'kp0'
        self.statusBar().showMessage(f"Click on: {first_kp}")
        self.overlay_text_lines = [
            f"Annotating: {self.annotations[hit]['class']}",
            f"Click on: {first_kp}"
        ]
        self._redraw()

    # ================= Dialog helpers =================
    def _ask_visibility(self):
        msg = QMessageBox(self)
        msg.setWindowTitle("Visibility")
        msg.setText("Select visibility for this keypoint:")
        b_vis   = msg.addButton("Visible", QMessageBox.AcceptRole)
        b_invis = msg.addButton("Occluded", QMessageBox.DestructiveRole)
        b_skip  = msg.addButton("Not labeled", QMessageBox.RejectRole)
        msg.exec_()
        clicked = msg.clickedButton()
        if clicked == b_vis:
            return 2
        if clicked == b_invis:
            return 1
        if clicked == b_skip:
            return 0
        return None

    def _ask_class(self):
        if len(self.annotations) >= self.expected_boxes:
            return None
        msg = QMessageBox(self)
        msg.setWindowTitle("Select Class")
        msg.setText("Which class does this bounding box belong to?")
        buttons = {}
        for cls in self.classes:
            btn = msg.addButton(cls, QMessageBox.ActionRole)
            buttons[btn] = cls
        msg.exec_()
        for btn, cls in buttons.items():
            if msg.clickedButton() == btn:
                return cls
        return None

    # ================= Persistence =================
    def _save_current_json(self):
        base = os.path.splitext(os.path.basename(self.current_image_path))[0]
        path = os.path.join(self.save_folder, base + ".json")
        with open(path, 'w', encoding='utf-8') as f:
            json.dump(self.annotations, f, indent=2, ensure_ascii=False)
        print("Saved:", path)

"""Interface PySide6: scène 2D et panneau d'automatisation."""
from __future__ import annotations
import sys
import colorsys
import json
import math
import re
import shutil
import tempfile
import copy
from enum import Enum
from itertools import count
from pathlib import Path
from PySide6.QtCore import Qt, QPointF, QRectF, QRect, QSettings, QSize, QProcess, QThread, Signal
from PySide6.QtGui import QAction, QActionGroup, QColor, QBrush, QPen, QPainter, QPixmap, QImage, QTransform, QFont, QKeySequence, QShortcut, QIcon, QUndoCommand, QUndoStack
from PySide6.QtWidgets import (QApplication, QMainWindow, QFileDialog, QMessageBox, QGraphicsView,
 QGraphicsScene, QGraphicsRectItem, QGraphicsPixmapItem, QGraphicsSimpleTextItem, QGraphicsItem, QDockWidget, QWidget, QFormLayout, QSpinBox,
 QDoubleSpinBox, QPushButton, QLabel, QComboBox, QTabWidget, QListWidget, QListWidgetItem, QVBoxLayout, QHBoxLayout,
 QDialog, QDialogButtonBox, QCheckBox, QLineEdit, QPlainTextEdit, QScrollArea, QGroupBox, QColorDialog, QRubberBand)
from .assets import AtlasCatalog
from .model import LevelDocument, GDObject
from .automation import remove_duplicates, cascade
from .beats import BeatAnalysis, detect_beats
from .video import extract_frames

# Frames fournis par GD sous forme d'un seul quart de roue/lame.
# Les autres tailles de la même famille sont déjà des sprites complets.
_QUARTER_SPRITES = {
    "darkblade_01_001.png",
    "blade_01_001.png",
    "blade_b_01_001.png",
    "blackCogwheel_01_001.png",
    "d_cartwheel_01_001.png",
    "d_cogwheel_01_001.png",
    "d_spikewheel_01_001.png",
    "lightBlade_01_001.png",
}
_DRAG_SESSIONS = count(1)
_TRIGGER_NAMES = {
    22:"Transition · Aucun", 23:"Transition · Fondu bas", 24:"Transition · Fondu haut",
    25:"Transition · Fondu gauche", 26:"Transition · Fondu droite",
    27:"Transition · Petit vers grand", 28:"Transition · Grand vers petit",
    29:"Couleur · Arrière-plan", 30:"Couleur · Sol", 31:"Start Pos",
    32:"Ghost Trail · Activer", 33:"Ghost Trail · Désactiver",
    55:"Transition · Fondu rapide", 56:"Transition · Fondu gauche", 57:"Transition · Fondu droite",
    58:"Transition · Rotation", 59:"Transition · Rotation inversée",
    105:"Ancien trigger couleur · Objet", 744:"Ancien trigger couleur · 3D",
    899:"Couleur", 900:"Ancien trigger couleur · Sol 2", 901:"Move",
    915:"Ancien trigger couleur · Ligne", 1006:"Pulse", 1007:"Alpha",
    1049:"Toggle", 1268:"Spawn", 1346:"Rotate", 1347:"Follow", 1520:"Shake",
    1585:"Animate", 1595:"Touch", 1611:"Count", 1612:"Hide Player",
    1613:"Show Player", 1616:"Stop", 1811:"Instant Count", 1812:"On Death",
    1814:"Follow Player Y", 1815:"Collision", 1817:"Pickup",
    1818:"Background Effect On", 1819:"Background Effect Off",
    1912:"Random", 1913:"Zoom", 1914:"Static Camera", 1915:"Camera Mode",
    1916:"Camera Offset", 1917:"Reverse", 1931:"End", 1932:"Player Control",
    1934:"Song", 1935:"Timewarp", 2015:"Camera Rotation", 2062:"Camera Edge",
    2066:"Gravity", 2067:"Scale", 2068:"Advanced Random", 2899:"Options",
    2900:"Rotate Gameplay", 2901:"Gameplay Offset", 2903:"Gradient", 2904:"Shader",
    2905:"Shader · ShockWave", 2907:"Shader · Shock Line", 2909:"Shader · Glitch",
    2910:"Shader · Chromatic", 2911:"Shader · Chromatic Glitch", 2912:"Shader · Pixelate",
    2913:"Shader · Lens Circle", 2914:"Shader · Radial Blur", 2915:"Shader · Motion Blur",
    2916:"Shader · Bulge", 2917:"Shader · Pinch", 2919:"Shader · Grayscale",
    2920:"Shader · Sepia", 2921:"Shader · Invert Color", 2922:"Shader · Hue",
    2923:"Shader · Edit Color", 2924:"Shader · Split Screen", 2925:"Camera Mode",
    2999:"Setup MG", 3006:"Area Move", 3007:"Area Rotate", 3008:"Area Scale",
    3009:"Area Fade", 3010:"Area Tint", 3011:"Edit Area Move", 3012:"Edit Area Rotate",
    3013:"Edit Area Scale", 3014:"Edit Area Fade", 3015:"Edit Area Tint",
    3016:"Advanced Follow", 3017:"Enter Move", 3018:"Enter Rotate", 3019:"Enter Scale",
    3020:"Enter Fade", 3021:"Enter Tint", 3022:"Teleport", 3023:"Enter Stop",
    3024:"Area Stop", 3029:"Change Background", 3030:"Change Ground",
    3031:"Change Middleground", 3033:"Keyframe Animation", 3600:"End",
    3602:"SFX", 3603:"Edit SFX", 3604:"Event Link", 3605:"Edit Song",
    3606:"Background Speed", 3607:"Sequence", 3608:"Spawn Particles",
    3609:"Instant Collision", 3612:"Middleground Speed", 3613:"UI Settings",
    3614:"Time", 3615:"Time Event", 3617:"Time Control", 3618:"Reset",
    3619:"Item Edit", 3620:"Item Compare", 3640:"Collision State",
    3641:"Persistent Item", 3655:"Collision State", 3660:"Edit Advanced Follow",
    3661:"Retarget Advanced Follow", 3662:"Link Visible", 3663:"Progress",
}

def trigger_display_name(object_id: int, frame_name: str) -> str:
    """Retourne un nom lisible au lieu du nom interne de la texture."""
    known=_TRIGGER_NAMES.get(object_id)
    if known:return known
    name=Path(frame_name).stem.removeprefix("edit_ee").removeprefix("edit_e")
    name=name.removesuffix("Btn").removesuffix("Com").replace("_"," ")
    name=re.sub(r"(?<=[a-z0-9])(?=[A-Z])"," ",name)
    return name.strip() or f"Trigger {object_id}"

_COLOR_TRIGGER_PRESETS = {29, 30, 105, 744, 900, 915}
_SIMPLE_TRIGGER_FIELDS = {
    "touch_trigger", "spawn_trigger", "multi_trigger", "multi_activate",
    "duration", "group_id", "target_id", "target_group_id",
    "color_channel", "target_channel", "opacity", "red", "green", "blue",
    "move_x", "move_y", "x_mod", "y_mod", "rotation", "scale",
    "fade_in", "hold", "fade_out", "easing", "ease_rate",
    "x", "y", "speed", "target_type", "color_type",
    "index", "spawn_id", "line_opacity", "curve", "close_loop",
}

def _snap_delta(value: float, origin: float) -> float:
    """Arrondit le déplacement à 30 unités sans changer l'alignement initial."""
    delta=value-origin
    steps=int((abs(delta)+15)//30) * (1 if delta >= 0 else -1)
    return origin + steps*30

class CallbackUndoCommand(QUndoCommand):
    """Commande réversible basée sur deux fonctions, pour les éditions du modèle."""
    def __init__(self,label,undo_callback,redo_callback,already_applied=False):
        super().__init__(label)
        self._undo_callback=undo_callback; self._redo_callback=redo_callback
        self._skip_first_redo=already_applied
    def undo(self): self._undo_callback()
    def redo(self):
        if self._skip_first_redo:
            self._skip_first_redo=False
            return
        self._redo_callback()

class BeatAnalysisWorker(QThread):
    """Analyse un MP3 sans bloquer l’interface."""
    result_ready=Signal(object)
    failed=Signal(str)
    def __init__(self,path,parent=None):
        super().__init__(parent); self.path=path
    def run(self):
        try:self.result_ready.emit(detect_beats(self.path))
        except Exception as exc:self.failed.emit(str(exc))

class EditablePixmapItem(QGraphicsPixmapItem):
    """Pixmap déplaçable qui répercute immédiatement sa position dans le modèle."""
    def __init__(self, pixmap, obj):
        super().__init__(pixmap)
        self.gd_object = obj
        self.setFlag(QGraphicsItem.GraphicsItemFlag.ItemIsSelectable)
        self.setFlag(QGraphicsItem.GraphicsItemFlag.ItemIsMovable)
        self.setFlag(QGraphicsItem.GraphicsItemFlag.ItemSendsGeometryChanges)
        self._dragging = False
        self.linked_items = []

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self._dragging = True
            self._drag_session = next(_DRAG_SESSIONS)
            self._move_before={}
            candidates=list(self.scene().selectedItems()) if self.scene() else []
            if self not in candidates:candidates.append(self)
            for item in candidates:
                obj=getattr(item,"gd_object",None)
                if obj is not None:self._move_before.setdefault(id(obj),(obj,obj.x,obj.y))
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event):
        super().mouseReleaseEvent(event)
        self._dragging = False
        before=list(getattr(self,"_move_before",{}).values()); self._move_before={}
        callback=getattr(self,"move_committed_callback",None)
        if callback and before:callback(before)

    def mouseDoubleClickEvent(self,event):
        callback=getattr(self,"configure_callback",None)
        if callback and event.button()==Qt.MouseButton.LeftButton:
            callback(self.gd_object); event.accept(); return
        super().mouseDoubleClickEvent(event)

    def itemChange(self, change, value):
        if change == QGraphicsItem.GraphicsItemChange.ItemPositionChange:
            dragger=self.scene().mouseGrabberItem() if self.scene() else None
            dragging=self._dragging or getattr(dragger,"_dragging",False)
            if dragging:
                # On quantifie le déplacement, pas la coordonnée absolue : un
                # objet déjà décalé conserve exactement son alignement initial.
                session=getattr(dragger,"_drag_session",getattr(self,"_drag_session",None))
                if getattr(self,"_snap_session",None) != session:
                    self._snap_session=session
                    self._snap_origin=self.pos()
                origin=self._snap_origin
                value=QPointF(_snap_delta(value.x(),origin.x()),
                              _snap_delta(value.y(),origin.y()))
        result = super().itemChange(change, value)
        if change == QGraphicsItem.GraphicsItemChange.ItemPositionHasChanged:
            self.gd_object.x = float(value.x())
            self.gd_object.y = -float(value.y())
            for sibling in self.linked_items:
                if sibling is not self and sibling.pos() != value:
                    sibling.setPos(value)
        return result

class GridView(QGraphicsView):
    """Grille à 30 unités/bloc, zoom molette et panoramique clic-molette."""
    def __init__(self):
        # Initialiser QObject/QGraphicsView avant de créer des enfants Qt.
        super().__init__()
        scene=QGraphicsScene(self)
        # Pas de BSP à maintenir pendant les déplacements fréquents d'objets;
        # pour les niveaux de taille courante, le hit-test linéaire reste léger.
        scene.setItemIndexMethod(QGraphicsScene.ItemIndexMethod.NoIndex)
        self.setScene(scene)
        self.setRenderHint(QPainter.RenderHint.Antialiasing)
        self.setTransformationAnchor(QGraphicsView.ViewportAnchor.AnchorUnderMouse)
        self.setBackgroundBrush(QColor("#151821")); self.pan = False
        self._space_down = False; self._pan_button = None
        self._shift_selecting=False; self._selection_start=QPointF()
        self._selection_before=[]; self._selection_band=None
        self.beat_guides: list[float]=[]
        self.keyboard_layout = "AZERTY"
        self.placement_enabled = False
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
    def wheelEvent(self, event): self.scale(1.15 if event.angleDelta().y()>0 else 1/1.15, 1.15 if event.angleDelta().y()>0 else 1/1.15)
    def mousePressEvent(self, e):
        pan_buttons=(Qt.MouseButton.MiddleButton, Qt.MouseButton.RightButton)
        if e.button() in pan_buttons or (self._space_down and e.button()==Qt.MouseButton.LeftButton):
            self.pan=True; self._pan_button=e.button(); self.last=e.position().toPoint()
            self.setCursor(Qt.CursorShape.ClosedHandCursor); e.accept(); return
        if e.button()==Qt.MouseButton.LeftButton and e.modifiers() & Qt.KeyboardModifier.ShiftModifier:
            self._shift_selecting=True; self._selection_start=e.position().toPoint()
            self._selection_before=list(self.scene().selectedItems())
            self._selection_band=QRubberBand(QRubberBand.Shape.Rectangle,self.viewport())
            self._selection_band.setGeometry(QRect(self._selection_start,QSize()))
            self._selection_band.show(); e.accept(); return
        if e.button()==Qt.MouseButton.LeftButton and self.placement_enabled:
            callback=getattr(self,"place_callback",None)
            if callback:
                point=self.mapToScene(e.position().toPoint())
                callback(point.x(),point.y())
            e.accept(); return
        super().mousePressEvent(e)
    def mouseMoveEvent(self,e):
        if self.pan:
            d=e.position().toPoint()-self.last; self.last=e.position().toPoint()
            self.horizontalScrollBar().setValue(self.horizontalScrollBar().value()-d.x()); self.verticalScrollBar().setValue(self.verticalScrollBar().value()-d.y()); return
        if self._shift_selecting:
            current=e.position().toPoint()
            self._selection_band.setGeometry(QRect(self._selection_start,current).normalized())
            return
        super().mouseMoveEvent(e)
    def mouseReleaseEvent(self,e):
        if self.pan and e.button()==self._pan_button:
            self.pan=False; self._pan_button=None
            cursor=Qt.CursorShape.CrossCursor if self.placement_enabled else Qt.CursorShape.OpenHandCursor if self._space_down else Qt.CursorShape.ArrowCursor
            self.setCursor(cursor)
            e.accept(); return
        if self._shift_selecting and e.button()==Qt.MouseButton.LeftButton:
            end=e.position().toPoint(); rect=QRect(self._selection_start,end).normalized()
            self._selection_band.hide(); self._selection_band.deleteLater(); self._selection_band=None
            self._shift_selecting=False
            if rect.width()<5 and rect.height()<5:
                target=self.itemAt(end)
                if target is not None and target.flags() & QGraphicsItem.GraphicsItemFlag.ItemIsSelectable:
                    target.setSelected(True)
            else:
                top_left=self.mapToScene(rect.topLeft()); bottom_right=self.mapToScene(rect.bottomRight())
                scene_rect=QRectF(top_left,bottom_right).normalized()
                for item in self.scene().items(scene_rect,Qt.ItemSelectionMode.IntersectsItemShape):
                    if item.flags() & QGraphicsItem.GraphicsItemFlag.ItemIsSelectable:item.setSelected(True)
            e.accept(); return
        super().mouseReleaseEvent(e)
    def keyPressEvent(self,e):
        if e.key()==Qt.Key.Key_Space and not e.isAutoRepeat():
            self._space_down=True; self.setCursor(Qt.CursorShape.OpenHandCursor); e.accept(); return
        horizontal={Qt.Key.Key_A:-120, Qt.Key.Key_D:120} if self.keyboard_layout == "QWERTY" else {Qt.Key.Key_Q:-120, Qt.Key.Key_D:120}
        directions={Qt.Key.Key_Left:-120,Qt.Key.Key_Right:120,**horizontal}
        if e.key() in directions:
            if self._nudge_selection(directions[e.key()] // 120,0,e): e.accept(); return
            self.horizontalScrollBar().setValue(self.horizontalScrollBar().value()+directions[e.key()]); e.accept(); return
        vertical={Qt.Key.Key_Up:-120,Qt.Key.Key_Down:120,
                  Qt.Key.Key_W if self.keyboard_layout == "QWERTY" else Qt.Key.Key_Z:-120,
                  Qt.Key.Key_S:120}
        if e.key() in vertical:
            if self._nudge_selection(0,-vertical[e.key()] // 120,e): e.accept(); return
            self.verticalScrollBar().setValue(self.verticalScrollBar().value()+vertical[e.key()]); e.accept(); return
        super().keyPressEvent(e)
    def _nudge_selection(self, dx, dy, event):
        selected=self.scene().selectedItems()
        objects={}
        for item in selected:
            obj=getattr(item,"gd_object",None)
            if obj is not None:
                entry=objects.setdefault(id(obj),[obj,[]])
                if all(item is not old for old in entry[1]): entry[1].append(item)
                for sibling in getattr(item,"linked_items",[]):
                    if all(sibling is not old for old in entry[1]): entry[1].append(sibling)
        if not objects: return False
        # Pas proche du comportement GD, avec un cran fin supplémentaire.
        mods=event.modifiers()
        step=1.0 if mods & Qt.KeyboardModifier.ShiftModifier else 0.1 if mods & Qt.KeyboardModifier.ControlModifier else 30.0
        move_x=dx*step; move_y=dy*step
        before=[]
        for obj,items in objects.values():
            before.append((obj,obj.x,obj.y))
            obj.x += move_x; obj.y += move_y
            for item in items:
                if isinstance(item,EditablePixmapItem): item.setPos(obj.x,-obj.y)
                else: item.setPos(item.pos()+QPointF(move_x,-move_y))
                item.setSelected(True)
                item.setToolTip(f"ID {obj.object_id} · x={obj.x:g} y={obj.y:g} · groupes {obj.groups}")
        callback=getattr(self,"move_committed_callback",None)
        if callback:callback(before)
        return True
    def keyReleaseEvent(self,e):
        if e.key()==Qt.Key.Key_Space and not e.isAutoRepeat():
            self._space_down=False
            if not self.pan:
                self.setCursor(Qt.CursorShape.CrossCursor if self.placement_enabled else Qt.CursorShape.ArrowCursor)
            e.accept(); return
        super().keyReleaseEvent(e)
    def drawBackground(self,painter,rect):
        painter.fillRect(rect,QColor("#151821")); painter.setPen(QPen(QColor("#29303e"),0))
        # À fort dézoom, garder environ 8 px entre les traits et borner leur
        # nombre. QPointF évite le débordement 32 bits de drawLine(int, ...).
        scale=max(abs(self.transform().m11()),1e-12)
        stride=max(30.0,8.0/scale,rect.width()/400,rect.height()/300)
        stride=math.ceil(stride/30)*30
        left=math.floor(rect.left()/stride)*stride
        right=math.ceil(rect.right()/stride)*stride
        top=math.floor(rect.top()/stride)*stride
        bottom=math.ceil(rect.bottom()/stride)*stride
        x=left
        while x<=right:
            painter.drawLine(QPointF(x,top),QPointF(x,bottom)); x+=stride
        y=top
        while y<=bottom:
            painter.drawLine(QPointF(left,y),QPointF(right,y)); y+=stride
        for index,x in enumerate(self.beat_guides):
            if rect.left()<=x<=rect.right():
                color=QColor("#e8a4ff") if index%4==0 else QColor("#80579a")
                painter.setPen(QPen(color,0,Qt.PenStyle.DashLine))
                painter.drawLine(QPointF(x,rect.top()),QPointF(x,rect.bottom()))
        # Repère horizontal du sol (y=0 dans les coordonnées affichées).
        painter.setPen(QPen(QColor("#8492a8"),0))
        painter.drawLine(QPointF(rect.left(),0),QPointF(rect.right(),0))
        # La limite gauche du niveau correspond au point de départ normal.
        painter.setPen(QPen(QColor("#38cfc4"),0,Qt.PenStyle.DashLine))
        painter.drawLine(QPointF(0,rect.top()),QPointF(0,rect.bottom()))
    def drawForeground(self,painter,rect):
        super().drawForeground(painter,rect)
        callback=getattr(self,"keyframe_links_callback",None)
        if callback is None:return
        painter.save()
        for x1,y1,x2,y2,opacity in callback():
            if opacity<=0:continue
            color=QColor(104,205,255,round(max(0,min(1,opacity))*220))
            painter.setPen(QPen(color,0,Qt.PenStyle.DashLine))
            painter.drawLine(QPointF(x1,-y1),QPointF(x2,-y2))
        painter.restore()

class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__(); self.setWindowTitle("GDLevelForge — Geometry Dash"); self.resize(1250,780)
        self.doc=LevelDocument.create_empty(); self.view=GridView(); self.setCentralWidget(self.view)
        self.undo_stack=QUndoStack(self); self._object_clipboard=[]; self._paste_count=0
        self._video_preview_hidden_groups:set[int]=set()
        self.view.refresh_callback = self.refresh
        self.view.keyframe_links_callback = self.keyframe_links
        self.view.move_committed_callback=self.commit_move
        escape_shortcut=QShortcut(QKeySequence(Qt.Key.Key_Escape),self)
        escape_shortcut.setContext(Qt.ShortcutContext.WindowShortcut)
        escape_shortcut.activated.connect(lambda: self.place_button.setChecked(False)
                                          if hasattr(self,"place_button") else None)
        self.atlas=AtlasCatalog(); self.background: QPixmap | None=None
        self._geometrize_process: QProcess | None=None
        self._geometrize_json_path: str | None=None
        self._geometrize_image_path: str | None=None
        file_menu=self.menuBar().addMenu("Fichier")
        edit_menu=self.menuBar().addMenu("Édition")
        window_menu=self.menuBar().addMenu("Fenêtre")
        tools_menu=self.menuBar().addMenu("Outils")
        undo_action=self.undo_stack.createUndoAction(self,"Annuler")
        undo_action.setShortcut(QKeySequence("Ctrl+Z"))
        redo_action=self.undo_stack.createRedoAction(self,"Rétablir")
        redo_action.setShortcuts([QKeySequence("Ctrl+Shift+Z"),QKeySequence("Ctrl+Y")])
        edit_menu.addAction(undo_action); edit_menu.addAction(redo_action); edit_menu.addSeparator()
        new_action=QAction("Nouveau",self); new_action.triggered.connect(self.new_level)
        open_action=QAction("Ouvrir…",self); open_action.setShortcut(QKeySequence(QKeySequence.StandardKey.Open)); open_action.triggered.connect(self.open_file)
        save_action=QAction("Enregistrer sous…",self); save_action.setShortcut(QKeySequence(QKeySequence.StandardKey.SaveAs)); save_action.triggered.connect(self.save_file)
        file_menu.addAction(new_action); file_menu.addAction(open_action); file_menu.addAction(save_action)
        file_menu.addSeparator()
        metadata_action=QAction("Infos du niveau…",self); metadata_action.triggered.connect(self.edit_metadata); file_menu.addAction(metadata_action)
        file_menu.addSeparator(); file_menu.addAction("Quitter",self.close)
        copy_action=QAction("Copier",self); copy_action.setShortcut(QKeySequence(QKeySequence.StandardKey.Copy)); copy_action.triggered.connect(self.copy_selected)
        paste_action=QAction("Coller",self); paste_action.setShortcut(QKeySequence(QKeySequence.StandardKey.Paste)); paste_action.triggered.connect(self.paste_objects)
        duplicate_action=QAction("Dupliquer",self); duplicate_action.setShortcut(QKeySequence("Ctrl+D")); duplicate_action.triggered.connect(self.duplicate_selected)
        delete_action=QAction("Supprimer",self); delete_action.setShortcuts([QKeySequence(Qt.Key.Key_Delete),QKeySequence(Qt.Key.Key_Backspace)]); delete_action.triggered.connect(self.delete_selected)
        for action in (copy_action,paste_action,duplicate_action,delete_action):edit_menu.addAction(action)
        for title,fn in [("Charger fond…",self.load_background),("Retirer fond",self.clear_background),
                         ("Nettoyer doublons",self.clean),("Image / Geometrize…",self.import_image),
                         ("Générer une cascade",self.make_cascade),("Configurer le trigger sélectionné",self.configure_selected_trigger),
                         ("Analyser les beats d’un MP3…",self.analyze_beats),
                         ("Importer un GIF/une vidéo en blocs…",self.import_video_as_blocks),
                         ("Effacer les repères de beat",self.clear_beat_guides)]:
            action=QAction(title,self); action.triggered.connect(fn); tools_menu.addAction(action)
        keyboard_menu=tools_menu.addMenu("Disposition du clavier")
        keyboard_group=QActionGroup(self); keyboard_group.setExclusive(True)
        self.layout_actions={}
        for layout in ("AZERTY","QWERTY"):
            action=QAction(layout,self); action.setCheckable(True); keyboard_group.addAction(action)
            keyboard_menu.addAction(action); self.layout_actions[layout]=action
            action.triggered.connect(lambda checked=False,value=layout: self.set_keyboard_layout(value) if checked else None)
        self.settings=QSettings("GDLevelForge","GDLevelForge")
        selected_layout=self.settings.value("keyboard/layout","AZERTY")
        if selected_layout not in self.layout_actions:selected_layout="AZERTY"
        self.layout_actions[selected_layout].setChecked(True)
        self.set_keyboard_layout(selected_layout)
        objects_dock=QDockWidget("Bibliothèque d’objets",self)
        objects_pane=QWidget(); objects_layout=QVBoxLayout(objects_pane)
        self.category_tabs=QTabWidget(); self.category_lists=[]
        self._category_ids=self.build_object_categories()
        for title,ids in self._category_ids:
            listing=QListWidget(); listing.setViewMode(QListWidget.ViewMode.IconMode)
            listing.setIconSize(QSize(44,44)); listing.setGridSize(QSize(68,70))
            listing.setResizeMode(QListWidget.ResizeMode.Adjust); listing.setMovement(QListWidget.Movement.Static)
            listing.setWrapping(True); listing.setSpacing(2); listing.setWordWrap(True)
            listing.itemClicked.connect(self.select_palette_object)
            self.category_lists.append(listing); self.category_tabs.addTab(listing,f"{title} ({len(ids)})")
        objects_layout.addWidget(self.category_tabs)
        palette_controls=QHBoxLayout()
        self.selected_object_label=QLabel("Choisis un objet")
        self.place_button=QPushButton("Placement désactivé")
        self.place_button.setCheckable(True); self.place_button.toggled.connect(self.set_place_mode)
        palette_controls.addWidget(self.selected_object_label,1); palette_controls.addWidget(self.place_button)
        objects_layout.addLayout(palette_controls)
        objects_dock.setWidget(objects_pane)
        self.addDockWidget(Qt.DockWidgetArea.BottomDockWidgetArea,objects_dock)
        window_menu.addAction(objects_dock.toggleViewAction())
        objects_dock.setMinimumHeight(190)
        self.view.place_callback=self.place_object_at
        self.category_tabs.currentChanged.connect(self.load_object_category)
        self.load_object_category(0)
        dock=QDockWidget("Automatisation",self); pane=QWidget(); form=QFormLayout(pane)
        self.kind=QComboBox(); self.kind.addItem("Move",901); self.kind.addItem("Alpha",1007)
        self.start=self.dec(0); self.end=self.dec(600); self.step=self.dec(30)
        self.group=QSpinBox(); self.group.setRange(1,999); self.group.setValue(1)
        self.count=QSpinBox(); self.count.setRange(1,999); self.count.setValue(20)
        for label,w in [("Type",self.kind),("Début X",self.start),("Fin X",self.end),("Pas",self.step),("Premier groupe",self.group),("Quantité",self.count)]: form.addRow(label,w)
        btn=QPushButton("Générer la cascade"); btn.clicked.connect(self.make_cascade); form.addRow(btn)
        configure=QPushButton("Configurer le trigger sélectionné")
        configure.setToolTip("Double-clique aussi un trigger dans la grille pour ouvrir sa configuration.")
        configure.clicked.connect(self.configure_selected_trigger); form.addRow(configure)
        self.show_keyframe_lines=QCheckBox("Afficher les liaisons Keyframe")
        self.show_keyframe_lines.setChecked(True)
        self.show_keyframe_lines.toggled.connect(lambda _checked: self.view.viewport().update())
        form.addRow(self.show_keyframe_lines)
        form.addRow(QLabel("Molette : zoom\nClic droit ou clic-molette : déplacer\nGlisser un objet : aimantation 30 unités\nFlèches : déplacer la sélection (30 unités)\nMaj + flèche : 1 unité · Ctrl + flèche : 0,1\nDisposition clavier : menu Outils\nGrille : 30 unités par bloc"))
        dock.setWidget(pane); self.addDockWidget(Qt.DockWidgetArea.RightDockWidgetArea,dock)
        window_menu.addAction(dock.toggleViewAction())
        self.refresh()
        self.statusBar().showMessage("Niveau vierge prêt — ajoute des objets depuis la bibliothèque en bas")
    def set_keyboard_layout(self, layout):
        self.view.keyboard_layout=layout
        self.settings.setValue("keyboard/layout",layout)
    def push_undo_command(self,label,undo_callback,redo_callback,already_applied=False):
        self.undo_stack.push(CallbackUndoCommand(label,undo_callback,redo_callback,already_applied))
    def _append_raw_objects(self,objects):
        if self.doc.backend is None:return
        present={id(raw) for raw in self.doc.backend.objects}
        for obj in objects:
            if obj.raw is not None and id(obj.raw) not in present:
                self.doc.backend.objects.append(obj.raw); present.add(id(obj.raw))
    def _remove_model_objects(self,objects):
        identities={id(obj) for obj in objects}
        self.doc.objects=[obj for obj in self.doc.objects if id(obj) not in identities]
        if self.doc.backend is not None:
            raw_ids={id(obj.raw) for obj in objects if obj.raw is not None}
            # GMDKit attend son type ObjectList pour sérialiser le champ k4;
            # remplacer par une liste Python ordinaire casse l’export.
            self.doc.backend.objects[:]=[raw for raw in self.doc.backend.objects if id(raw) not in raw_ids]
        self.refresh()
    def _restore_model_objects(self,entries):
        for index,obj in sorted(entries,key=lambda entry:entry[0]):
            if all(obj is not current for current in self.doc.objects):
                self.doc.objects.insert(min(index,len(self.doc.objects)),obj)
        self._append_raw_objects([obj for _,obj in entries]); self.refresh()
    def available_group_ids(self,count):
        used=set()
        for obj in self.doc.objects:
            used.update(int(group) for group in obj.groups if 0<int(group)<=9999)
            if obj.raw is None:continue
            try:interface=obj.raw.interface
            except (AttributeError,TypeError):continue
            for name in ("group_id","target_id","target_group_id","spawn_id"):
                try:value=getattr(interface,name)
                except (AttributeError,KeyError,TypeError):continue
                try:value=int(value)
                except (TypeError,ValueError):continue
                if 0<value<=9999:used.add(value)
        available=[group for group in range(1,10000) if group not in used]
        if len(available)<count:
            raise ValueError(f"Il faut {count} groupes libres, mais il n’en reste que {len(available)}.")
        return available[:count]
    def push_add_objects(self,objects,label="Ajouter des objets",select=True):
        objects=list(objects)
        if not objects:return
        def redo():
            present={id(obj) for obj in self.doc.objects}
            self.doc.objects.extend(obj for obj in objects if id(obj) not in present)
            self._append_raw_objects(objects); self.refresh()
            if select:
                for item in self.view.scene().items():
                    if any(getattr(item,"gd_object",None) is obj for obj in objects): item.setSelected(True)
        def undo(): self._remove_model_objects(objects)
        self.push_undo_command(label,undo,redo)
    def push_remove_objects(self,objects,label="Supprimer des objets"):
        identities={id(obj) for obj in objects}
        entries=[(index,obj) for index,obj in enumerate(self.doc.objects) if id(obj) in identities]
        if not entries:return
        def undo():self._restore_model_objects(entries)
        def redo():self._remove_model_objects([obj for _,obj in entries])
        self.push_undo_command(label,undo,redo)
    def commit_move(self,before):
        after=[(obj,obj.x,obj.y) for obj,_,_ in before]
        changed=[(obj,(old_x,old_y),(new_x,new_y)) for (obj,old_x,old_y),(_,new_x,new_y) in zip(before,after)
                 if abs(old_x-new_x)>1e-8 or abs(old_y-new_y)>1e-8]
        if not changed:return
        def apply(positions):
            for obj,x,y in positions:
                obj.x=x; obj.y=y
                if obj.raw is not None:
                    try:
                        from gmdkit.models.interfaces import BaseObject
                        base=obj.raw.require_interface(BaseObject); base.x=x; base.y=y
                    except (AttributeError,TypeError):pass
            self.refresh()
        old=[(obj,xy[0],xy[1]) for obj,xy,_ in changed]
        new=[(obj,xy[0],xy[1]) for obj,_,xy in changed]
        self.push_undo_command("Déplacer la sélection",lambda:apply(old),lambda:apply(new),already_applied=True)
    def capture_object_state(self,obj):
        keys=("x","y","rotation","scale","scale_x","scale_y","groups","z_layer","color_1","color_2","text","color_rgb")
        return {**{key:copy.deepcopy(getattr(obj,key)) for key in keys},"raw":copy.deepcopy(obj.raw)}
    def restore_object_state(self,obj,state):
        old_raw=obj.raw
        for key,value in state.items():
            if key!="raw":setattr(obj,key,copy.deepcopy(value))
        new_raw=copy.deepcopy(state["raw"]); obj.raw=new_raw
        if self.doc.backend is not None:
            replaced=False; updated=[]
            for raw in self.doc.backend.objects:
                if old_raw is not None and raw is old_raw:
                    if new_raw is not None:updated.append(new_raw); replaced=True
                else:updated.append(raw)
            if new_raw is not None and not replaced and all(raw is not new_raw for raw in updated):updated.append(new_raw)
            # Garder l’instance ObjectList attendue par le sérialiseur gmdkit.
            self.doc.backend.objects[:]=updated
        self.refresh()
    def copy_selected(self):
        selected=[]
        for item in self.view.scene().selectedItems():
            obj=getattr(item,"gd_object",None)
            if obj is not None and all(obj is not old for old in selected):selected.append(obj)
        if not selected:return
        self._object_clipboard=[copy.deepcopy(obj) for obj in selected]; self._paste_count=0
        self.statusBar().showMessage(f"{len(selected)} objet(s) copié(s)")
    def paste_objects(self):
        if not self._object_clipboard:return
        from gmdkit.models.interfaces import BaseObject
        self._paste_count+=1
        copies=[]
        # Chaque collage décale le groupe d’un bloc vers la droite, sans
        # modifier sa hauteur ni son espacement interne.
        offset_x=30.0*self._paste_count; offset_y=0.0
        for source in self._object_clipboard:
            obj=copy.deepcopy(source); obj.x+=offset_x; obj.y+=offset_y
            if obj.raw is not None:
                try:
                    base=obj.raw.require_interface(BaseObject); base.x=obj.x; base.y=obj.y
                except (AttributeError,TypeError):pass
            if obj.object_id==3032:
                try:
                    keyframe=self.keyframe_interface(obj); group_id=int(keyframe.group_id)
                    indexes=[int(self.keyframe_interface(old).index) for old in self.doc.objects
                             if old.object_id==3032 and int(self.keyframe_interface(old).group_id)==group_id]
                    indexes.extend(int(self.keyframe_interface(old).index) for old in copies
                                   if old.object_id==3032 and int(self.keyframe_interface(old).group_id)==group_id)
                    keyframe.index=max(indexes,default=0)+1
                except (AttributeError,KeyError,TypeError,ValueError):pass
            copies.append(obj)
        self.push_add_objects(copies,"Coller les objets")
        self.statusBar().showMessage(f"{len(copies)} objet(s) collé(s)")
    def duplicate_selected(self):
        self.copy_selected()
        self.paste_objects()
    def build_object_categories(self):
        from gmdkit import Object
        labels=[("Blocs",{0,21,25}), ("Dangers",{2,47}), ("Décorations",{7}),
                ("Portails",{3,4,5,6,14,15,16,17,18,19,23,24,26,27,28,33,41,42}),
                ("Orbes",{11,12,13,29,32,35,36,37,38,43,46}), ("Pads",{8,9,10,44}),
                ("Déclencheurs",{20,45}), ("Autres",set())]
        grouped={name:[] for name,_ in labels}
        for object_id in sorted(Object.get_frame_ids()):
            frame=Object.get_frame(object_id)
            if frame is None: continue
            # gmdkit classe par erreur l'ID 34 comme bloc solide avec l'icône
            # StartPos; ce n'est pas un objet plaçable du jeu de base.
            if object_id==34: continue
            # Ces IDs sont des presets historiques de couleur avec la même
            # icône; le trigger 899 permet de cibler ces canaux directement.
            if object_id in _COLOR_TRIGGER_PRESETS: continue
            # Tous les triggers gmdkit restent dans la bibliothèque, même
            # quand leur sprite éditeur manque dans les atlas importés.
            is_keyframe=object_id==3032
            if self.atlas.object_sprite(object_id) is None and not (frame.is_trigger or is_keyframe): continue
            kind=int(frame.object_type)
            name="Déclencheurs" if object_id==31 or frame.is_trigger or is_keyframe else next((label for label,kinds in labels if kind in kinds),"Autres")
            grouped[name].append(object_id)
        return [(name,grouped[name]) for name,_ in labels]
    def load_object_category(self,index):
        if not 0 <= index < len(self.category_lists): return
        listing=self.category_lists[index]
        if listing.count(): return
        _,ids=self._category_ids[index]
        for object_id in ids:
            sprite=self.atlas.object_sprite(object_id)
            try:
                from gmdkit import Object
                frame=Object.get_frame(object_id)
            except (ImportError,AttributeError,TypeError): frame=None
            if sprite is None and frame and (frame.is_trigger or object_id==3032):
                # Icône synthétique pour les triggers absents des atlas.
                sprite=QPixmap(44,44); sprite.fill(Qt.GlobalColor.transparent)
                painter=QPainter(sprite); painter.setRenderHint(QPainter.RenderHint.Antialiasing)
                painter.setPen(QPen(QColor("#42e3d6"),2)); painter.setBrush(QColor("#183b43"))
                painter.drawRoundedRect(2,2,40,40,7,7)
                painter.setPen(QPen(QColor("#e8ffff"))); painter.setFont(QFont("DejaVu Sans",19,QFont.Weight.Bold))
                painter.drawText(sprite.rect(),Qt.AlignmentFlag.AlignCenter,"S" if object_id==31 else "T")
                painter.end()
            elif sprite is None: continue
            frame_name=""
            try: frame_name=frame.frame
            except AttributeError: pass
            thumb=sprite.scaled(44,44,Qt.AspectRatioMode.KeepAspectRatio,
                               Qt.TransformationMode.SmoothTransformation)
            item=QListWidgetItem(QIcon(thumb),str(object_id))
            item.setData(Qt.ItemDataRole.UserRole,object_id)
            item.setToolTip(f"ID {object_id} · {frame_name}")
            listing.addItem(item)
    def select_palette_object(self,item):
        object_id=int(item.data(Qt.ItemDataRole.UserRole))
        self.selected_object_id=object_id
        self.selected_object_label.setText(f"Objet sélectionné : {object_id} · {item.toolTip().split(' · ',1)[-1]}")
        if self.doc.backend is not None and not self.place_button.isChecked():
            self.place_button.setChecked(True)
    def set_place_mode(self, enabled):
        if enabled and self.doc.backend is None:
            self.statusBar().showMessage("Ouvre un niveau avant de placer des objets")
            self.place_button.setChecked(False)
            return
        self.view.placement_enabled=enabled
        self.view.setCursor(Qt.CursorShape.CrossCursor if enabled else Qt.CursorShape.ArrowCursor)
        self.place_button.setText("Cliquer dans le niveau…" if enabled else "Placement désactivé")
    def configure_selected_trigger(self):
        selected=[]
        for item in self.view.scene().selectedItems():
            obj=getattr(item,"gd_object",None)
            if obj is not None and all(obj is not old for old in selected): selected.append(obj)
        if len(selected)!=1:
            QMessageBox.information(self,"Configuration trigger","Sélectionne un seul trigger dans la grille.")
            return
        self.configure_trigger(selected[0])
    def configure_trigger(self,obj):
        """Édite les champs connus par gmdkit pour le trigger sélectionné."""
        from gmdkit import Object
        from gmdkit.models.interfaces.base import BaseObject
        from gmdkit.models.prop.color import HSV
        from gmdkit.models.prop.groups import IDList

        frame=Object.get_frame(obj.object_id)
        if frame is None or not (frame.is_trigger or obj.object_id==3032):
            QMessageBox.information(self,"Pas un trigger",f"L’objet ID {obj.object_id} n’est pas défini comme trigger par gmdkit.")
            return
        before_state=self.capture_object_state(obj)
        raw=obj.raw or Object.from_editor(obj.object_id,obj.x,obj.y)
        try:
            if obj.object_id==3032:
                obj.raw=raw
                interface=self.keyframe_interface(obj)
            else: interface=raw.interface
        except (AttributeError,TypeError,ValueError) as exc:
            QMessageBox.warning(self,"Configuration impossible",f"gmdkit ne connaît pas les propriétés de ce trigger : {exc}")
            return

        dialog=QDialog(self); dialog.setWindowTitle(f"Configurer le trigger · ID {obj.object_id}")
        dialog.resize(440,600)
        outer=QVBoxLayout(dialog); scroll=QScrollArea(); scroll.setWidgetResizable(True)
        content=QWidget(); content_layout=QVBoxLayout(content)
        common_box=QGroupBox("Commun"); common_form=QFormLayout(common_box)
        simple_box=QGroupBox("Réglages essentiels"); simple_form=QFormLayout(simple_box)
        advanced_toggle=QCheckBox("Afficher les réglages avancés")
        advanced_box=QGroupBox("Réglages avancés"); advanced_form=QFormLayout(advanced_box)
        advanced_box.setVisible(False)
        content_layout.addWidget(common_box); content_layout.addWidget(simple_box)
        content_layout.addWidget(advanced_toggle); content_layout.addWidget(advanced_box)
        content_layout.addStretch(1); scroll.setWidget(content); outer.addWidget(scroll)
        advanced_toggle.toggled.connect(advanced_box.setVisible)
        def number_field(value, decimals=0):
            if decimals:
                widget=QDoubleSpinBox(); widget.setRange(-1_000_000_000,1_000_000_000)
                widget.setDecimals(3); widget.setSingleStep(.1); widget.setValue(float(value))
            else:
                widget=QSpinBox(); widget.setRange(-1_000_000_000,1_000_000_000); widget.setValue(int(value))
            return widget

        x_widget=number_field(obj.x,3); y_widget=number_field(obj.y,3); rotation_widget=number_field(obj.rotation,3)
        groups_widget=QLineEdit(", ".join(str(group) for group in obj.groups))
        groups_widget.setToolTip("Groupes assignés à l’objet; différent du Group ID cible des Keyframes.")
        common_form.addRow("Position X",x_widget); common_form.addRow("Position Y",y_widget)
        common_form.addRow("Rotation",rotation_widget); common_form.addRow("Groupes de l’objet",groups_widget)
        editors={}; simple_count=0; advanced_count=0
        rgb_editor=None
        try:
            rgb_editor={"value":tuple(max(0,min(255,int(getattr(interface,name)))) for name in ("red","green","blue"))}
        except (AttributeError,KeyError,TypeError,ValueError):
            rgb_editor=None
        if rgb_editor is not None:
            color_row=QWidget(); color_layout=QHBoxLayout(color_row); color_layout.setContentsMargins(0,0,0,0)
            color_button=QPushButton("Choisir une couleur…"); color_preview=QLabel()
            color_preview.setFixedSize(72,28); color_layout.addWidget(color_button); color_layout.addWidget(color_preview); color_layout.addStretch(1)
            def show_rgb(rgb):
                color=QColor(*rgb); color_preview.setStyleSheet(f"background-color: {color.name()}; border: 1px solid #dddddd; border-radius: 4px;")
                color_preview.setText(color.name().upper()); color_preview.setAlignment(Qt.AlignmentFlag.AlignCenter)
                color_preview.setStyleSheet(color_preview.styleSheet()+"; color: white; font-weight: bold;")
            show_rgb(rgb_editor["value"])
            def choose_rgb():
                original=rgb_editor["value"]
                picker=QColorDialog(QColor(*original),dialog); picker.setOption(QColorDialog.ColorDialogOption.ShowAlphaChannel,False)
                picker.currentColorChanged.connect(lambda color: show_rgb((color.red(),color.green(),color.blue())))
                if picker.exec()==QDialog.DialogCode.Accepted:
                    color=picker.selectedColor(); rgb_editor["value"]=(color.red(),color.green(),color.blue())
                show_rgb(rgb_editor["value"] if picker.result()==QDialog.DialogCode.Accepted else original)
            color_button.clicked.connect(choose_rgb)
            simple_form.addRow("Couleur",color_row); editors["__rgb__"]=(rgb_editor,"rgb")
        classes=[]
        for cls in type(interface).__mro__:
            if cls is object: break
            if cls is BaseObject:
                # StartPosition hérite aussi des réglages de gameplay via
                # StartSettings, placés après BaseObject dans son MRO.
                if obj.object_id==31: continue
                break
            classes.append(cls)
        for cls in reversed(classes):
            for name in cls.__dict__.get("__annotations__",{}):
                if name in editors or name.startswith("_"): continue
                if rgb_editor is not None and name in {"red","green","blue"}: continue
                try: value=getattr(interface,name)
                except (AttributeError,KeyError,TypeError,ValueError): continue
                if isinstance(value,bool):
                    widget=QCheckBox(); widget.setChecked(value); kind="bool"
                elif isinstance(value,Enum):
                    widget=QComboBox()
                    for option in type(value): widget.addItem(option.name.replace("_"," ").title(),option)
                    index=widget.findData(value)
                    if index>=0: widget.setCurrentIndex(index)
                    kind="enum"
                elif isinstance(value,HSV):
                    widget=QWidget(); row=QHBoxLayout(widget); row.setContentsMargins(0,0,0,0)
                    controls=[]
                    for label,current,maximum in (("H",value.hue,360),("S",value.saturation,1),("V",value.value,1)):
                        spin=QDoubleSpinBox(); spin.setRange(0,maximum); spin.setDecimals(3); spin.setPrefix(label+" "); spin.setValue(float(current)); row.addWidget(spin); controls.append(spin)
                    sat_add=QCheckBox("S+"); val_add=QCheckBox("V+")
                    sat_add.setChecked(value.saturation_add); val_add.setChecked(value.value_add)
                    row.addWidget(sat_add); row.addWidget(val_add)
                    hsv_preview=QLabel(); hsv_preview.setFixedSize(34,24); row.addWidget(hsv_preview)
                    def refresh_hsv_preview(_value=None,spins=controls,preview=hsv_preview):
                        red,green,blue=colorsys.hsv_to_rgb((spins[0].value()%360)/360,spins[1].value(),spins[2].value())
                        color=QColor(round(red*255),round(green*255),round(blue*255))
                        preview.setStyleSheet(f"background-color: {color.name()}; border: 1px solid #dddddd; border-radius: 4px;")
                    refresh_hsv_preview()
                    for spin in controls: spin.valueChanged.connect(refresh_hsv_preview)
                    hsv_button=QPushButton("Couleur…"); row.addWidget(hsv_button)
                    def choose_hsv_color(spins=controls,update=refresh_hsv_preview,parent=dialog):
                        red,green,blue=colorsys.hsv_to_rgb((spins[0].value()%360)/360,spins[1].value(),spins[2].value())
                        initial=QColor(round(red*255),round(green*255),round(blue*255))
                        picker=QColorDialog(initial,parent); picker.setOption(QColorDialog.ColorDialogOption.ShowAlphaChannel,False)
                        if picker.exec()==QDialog.DialogCode.Accepted:
                            color=picker.selectedColor(); hue,saturation,brightness=colorsys.rgb_to_hsv(color.redF(),color.greenF(),color.blueF())
                            spins[0].setValue(hue*360); spins[1].setValue(saturation); spins[2].setValue(brightness)
                        update()
                    hsv_button.clicked.connect(choose_hsv_color)
                    kind=("hsv",controls,sat_add,val_add)
                elif isinstance(value,float): widget=number_field(value,3); kind="number"
                elif isinstance(value,int): widget=number_field(value); kind="number"
                elif isinstance(value,str): widget=QLineEdit(value); kind="text"
                else:
                    continue
                label=("Group ID" if name=="group_id" and obj.object_id==3032
                       else name.replace("_"," ").capitalize())
                if name=="group_id" and obj.object_id==3032:
                    widget.setToolTip("Même valeur sur chaque point Keyframe de l’animation. C’est différent de « Groupes de l’objet ».")
                if name in _SIMPLE_TRIGGER_FIELDS:
                    simple_form.addRow(label,widget); simple_count+=1
                else:
                    advanced_form.addRow(label,widget); advanced_count+=1
                editors[name]=(widget,kind)
        if simple_count==0:
            simple_form.addRow(QLabel("Aucun réglage essentiel fourni pour ce trigger."))
        advanced_toggle.setVisible(advanced_count>0)

        buttons=QHBoxLayout(); cancel=QPushButton("Annuler"); apply=QPushButton("Appliquer")
        apply.setDefault(True); apply.setAutoDefault(True); apply.setFocus()
        buttons.addWidget(cancel); buttons.addStretch(1); buttons.addWidget(apply); outer.addLayout(buttons)
        cancel.clicked.connect(dialog.reject); apply.clicked.connect(dialog.accept)
        if dialog.exec()!=QDialog.DialogCode.Accepted:return
        try:
            groups=[int(token) for token in groups_widget.text().replace(";",",").split(",") if token.strip()]
        except ValueError:
            QMessageBox.warning(self,"Groupes invalides","Entre les groupes sous la forme 1, 2, 3.")
            return
        obj.x=float(x_widget.value()); obj.y=float(y_widget.value()); obj.rotation=float(rotation_widget.value())
        obj.groups=groups; obj.raw=raw
        interface.x=obj.x; interface.y=obj.y; interface.rotation=obj.rotation; interface.groups=IDList(groups)
        for name,(widget,kind) in editors.items():
            if kind=="rgb":
                interface.red,interface.green,interface.blue=widget["value"]
                continue
            if kind=="bool": value=widget.isChecked()
            elif kind=="enum": value=widget.currentData()
            elif kind=="number": value=widget.value()
            elif kind=="text": value=widget.text()
            else:
                _,controls,sat_add,val_add=kind
                value=HSV(controls[0].value(),controls[1].value(),controls[2].value(),sat_add.isChecked(),val_add.isChecked())
            setattr(interface,name,value)
        after_state=self.capture_object_state(obj)
        self.push_undo_command("Configurer le trigger",
            lambda:self.restore_object_state(obj,before_state),
            lambda:self.restore_object_state(obj,after_state),already_applied=True)
        self.refresh()
        self.statusBar().showMessage(f"Trigger ID {obj.object_id} configuré")
    def place_object_at(self, scene_x, scene_y):
        if self.doc.backend is None: return
        x=_snap_delta(scene_x,15)
        y=_snap_delta(-scene_y,15)
        object_id=getattr(self,"selected_object_id",None)
        if object_id is None: return
        obj=GDObject(object_id,x,y)
        if object_id==3032:
            try:
                interface=self.keyframe_interface(obj)
                group_id=int(interface.group_id)
                indexes=[]
                for existing in self.doc.objects:
                    if existing.object_id!=3032: continue
                    old=self.keyframe_interface(existing)
                    if int(old.group_id)==group_id: indexes.append(int(old.index))
                interface.index=max(indexes,default=0)+1
            except (AttributeError,KeyError,TypeError,ValueError) as exc:
                QMessageBox.warning(self,"Keyframe impossible",f"Impossible de préparer le point Keyframe : {exc}")
                return
        self.push_add_objects([obj],"Placer un objet")
        self.statusBar().showMessage(f"Objet ID {obj.object_id} placé en x={x:g}, y={y:g}")
    @staticmethod
    def dec(v):
        w=QDoubleSpinBox(); w.setRange(-1e6,1e6); w.setDecimals(2); w.setValue(v); return w
    def open_file(self):
        path,_=QFileDialog.getOpenFileName(self,"Ouvrir un niveau","","Geometry Dash (*.gmd *.gdlvl *.gdlevel *.gmdl)")
        if not path:return
        try:
            self.doc=LevelDocument.open(path); self.undo_stack.clear()
            self.view.beat_guides.clear()
            self._video_preview_hidden_groups.clear()
            self.refresh(); self.sync_level_title(); self.statusBar().showMessage(f"{Path(path).name} · {len(self.doc.objects)} objets reconnus")
        except Exception as e: QMessageBox.critical(self,"Ouverture impossible",str(e))
    def new_level(self):
        """Remplace immédiatement la session par un niveau vierge."""
        try:
            self.doc=LevelDocument.create_empty()
            self.undo_stack.clear()
            self.background=None
            self.view.beat_guides.clear()
            self._video_preview_hidden_groups.clear()
            self.refresh()
            self.sync_level_title()
            self.statusBar().showMessage("Niveau vierge prêt — ajoute des objets depuis la bibliothèque en bas")
        except Exception as e:
            QMessageBox.critical(self,"Création impossible",str(e))
    def sync_level_title(self):
        name=str(getattr(self.doc.backend,"name","") or "Nouveau niveau")
        self.setWindowTitle(f"GDLevelForge — {name}")
    def save_file(self):
        if self.doc.backend is None: QMessageBox.information(self,"Aucun niveau","Ouvre d'abord un niveau."); return
        path,_=QFileDialog.getSaveFileName(self,"Exporter une copie","level-copy.gdlvl","Niveau (*.gmd *.gdlvl *.gdlevel)")
        if path:
            try:self.doc.save(path); QMessageBox.information(self,"Export terminé",f"Copie enregistrée:\n{path}")
            except Exception as e: QMessageBox.critical(self,"Export impossible",str(e))
    def keyframe_interface(self,obj):
        """Retourne l'interface Keyframe, en initialisant les valeurs éditeur si besoin."""
        from gmdkit import Object
        if obj.raw is None: obj.raw=Object.from_editor(3032,obj.x,obj.y)
        interface=obj.raw.interface
        # gmdkit laisse certains champs absents dans les points Keyframe vierges;
        # on les matérialise pour le formulaire et le calcul des liaisons.
        for name,value in (("group_id",0),("index",1),("line_opacity",1.0),("close_loop",False)):
            try: getattr(interface,name)
            except KeyError: setattr(interface,name,value)
        return interface
    def keyframe_links(self):
        """Construit les segments visibles entre keyframes du même groupe cible."""
        if not getattr(self,"show_keyframe_lines",None) or not self.show_keyframe_lines.isChecked(): return []
        groups={}
        for obj in self.doc.objects:
            if obj.object_id!=3032: continue
            try:
                interface=self.keyframe_interface(obj)
                group_id=int(interface.group_id)
                if group_id<=0: continue
                index=int(interface.index)
                opacity=float(interface.line_opacity)
                close_loop=bool(interface.close_loop)
                groups.setdefault(group_id,[]).append((index,obj.x,obj.y,opacity,close_loop))
            except (AttributeError,KeyError,TypeError,ValueError):
                continue
        links=[]
        for frames in groups.values():
            frames.sort(key=lambda frame:(frame[0],frame[1]))
            for first,second in zip(frames,frames[1:]):
                links.append((first[1],first[2],second[1],second[2],min(first[3],second[3])))
            if len(frames)>2 and frames[-1][4]:
                first,last=frames[0],frames[-1]
                links.append((last[1],last[2],first[1],first[2],min(last[3],first[3])))
        return links
    def edit_metadata(self):
        """Édite le titre, la description et le morceau du niveau courant."""
        if self.doc.backend is None:
            QMessageBox.information(self,"Aucun niveau","Crée ou ouvre un niveau avant de modifier ses informations.")
            return
        from gmdkit.models.enums import OfficialSongs

        backend=self.doc.backend
        dialog=QDialog(self); dialog.setWindowTitle("Infos du niveau")
        form=QFormLayout(dialog)
        title=QLineEdit(str(getattr(backend,"name","") or ""))
        description=QPlainTextEdit(str(getattr(backend,"description","") or ""))
        description.setPlaceholderText("Description du niveau…")
        song=QComboBox()
        for official in OfficialSongs:
            label=official.name.replace("_"," ").title()
            song.addItem(label,int(official))
        song.addItem("Morceau personnalisé (ID Newgrounds)","custom")
        raw_official=getattr(backend,"official_song_id",OfficialSongs.STEREO_MADNESS)
        try: official_id=int(raw_official)
        except (TypeError,ValueError): official_id=int(OfficialSongs.STEREO_MADNESS)
        # k45 est absent des niveaux sans morceau personnalisé; dans gmdkit,
        # getattr ne suffit pas car le descripteur lève KeyError.
        try: custom_id=int(backend.song_id or 0)
        except (AttributeError,KeyError,TypeError,ValueError): custom_id=0
        custom_song=custom_id>0
        selected_song="custom" if custom_song else official_id
        song_index=song.findData(selected_song)
        if song_index<0 and not custom_song:
            song.addItem(f"Morceau officiel inconnu (ID {official_id})",official_id)
            song_index=song.count()-1
        song.setCurrentIndex(song_index if song_index>=0 else 0)
        custom=QSpinBox(); custom.setRange(1,99_999_999); custom.setValue(max(1,custom_id))
        custom.setEnabled(custom_song)
        song.currentIndexChanged.connect(lambda _index: custom.setEnabled(song.currentData()=="custom"))
        form.addRow("Titre",title)
        form.addRow("Description",description)
        form.addRow("Musique",song)
        form.addRow("ID du morceau personnalisé",custom)
        buttons=QHBoxLayout(); cancel=QPushButton("Annuler"); apply=QPushButton("Appliquer")
        apply.setDefault(True); apply.setAutoDefault(True); apply.setFocus()
        buttons.addWidget(cancel); buttons.addStretch(1); buttons.addWidget(apply); form.addRow(buttons)
        cancel.clicked.connect(dialog.reject); apply.clicked.connect(dialog.accept)
        if dialog.exec()!=QDialog.DialogCode.Accepted:return
        backend.name=title.text().strip() or "Unnamed"
        backend.description=description.toPlainText()
        if song.currentData()=="custom":
            backend.song_id=custom.value()
        else:
            backend.song_id=0
            backend.official_song_id=OfficialSongs(int(song.currentData()))
        self.sync_level_title()
        self.statusBar().showMessage("Informations du niveau modifiées")
    def refresh(self):
        scene=self.view.scene(); scene.clear()
        xs=[o.x for o in self.doc.objects]; ys=[-o.y for o in self.doc.objects]
        left=min(-600,min(xs,default=0)-600)
        right=max(18000,max(xs,default=0)+1800)
        top=min(-900,min(ys,default=0)-600)
        bottom=max(900,max(ys,default=0)+600)
        scene.setSceneRect(left,top,right-left,bottom-top)
        if self.background and not self.background.isNull():
            bg=QGraphicsPixmapItem(self.background)
            bg.setTransformationMode(Qt.TransformationMode.SmoothTransformation)
            bg.setOpacity(.28)
            bg.setScale(max((right-left)/self.background.width(),(bottom-top)/self.background.height()))
            bg.setPos(left,top); bg.setZValue(-1000); scene.addItem(bg)
        for o in self.doc.objects: self.add_object_visual(o)
    def add_object_visual(self,o):
        scene=self.view.scene()
        if o.text is not None:
            item=QGraphicsSimpleTextItem(o.text)
            item.setFont(QFont("DejaVu Sans",16))
            color=self.doc.palette.get(o.color_1) if o.color_1 is not None else None
            item.setBrush(QBrush(QColor(*(color or (255,255,255)))))
            bounds=item.boundingRect(); item.setTransformOriginPoint(bounds.center())
            item.setTransform(QTransform.fromScale(o.scale_x,o.scale_y)); item.setRotation(o.rotation)
            item.setPos(o.x-bounds.center().x(),-o.y-bounds.center().y())
            item.setFlag(QGraphicsItem.GraphicsItemFlag.ItemIsSelectable); item.gd_object=o
            item.setVisible(not any(group in self._video_preview_hidden_groups for group in o.groups))
            item.setToolTip(f"Texte · {o.text} · x={o.x:g} y={o.y:g}"); scene.addItem(item)
            return
        sprite=self.atlas.object_sprite(o.object_id)
        if sprite is None:
            item=QGraphicsRectItem(-12,-12,24,24)
            missing_info={14:"ID inutilisé (aucun sprite dans GD)",
                          37:"élément interne d’une décoration, non plaçable seul",
                          38:"ID inutilisé (aucun sprite dans GD)",
                          42:"ancien trigger BG Effect ON, retiré de GD",
                          43:"ancien trigger BG Effect OFF, retiré de GD",
                          44:"checkpoint interne, non plaçable seul"}
            item.setBrush(QBrush(QColor("#ff62b0" if o.object_id in (901,1007,42,43) else "#c8ff4d")))
            item.setPen(QPen(QColor("#f4f7ff"),1)); item.setPos(o.x,-o.y)
            item.setFlag(QGraphicsItem.GraphicsItemFlag.ItemIsSelectable); item.gd_object=o
            item.setVisible(not any(group in self._video_preview_hidden_groups for group in o.groups))
            reason=missing_info.get(o.object_id,"Sprite absent des atlas installés")
            item.setToolTip(f"ID {o.object_id} · {reason} · x={o.x:g} y={o.y:g} · groupes {o.groups}")
            scene.addItem(item); return
        from gmdkit import Object
        frame=Object.get_frame(o.object_id)
        channel=o.color_1
        if channel is None and frame and frame.main_color not in (0,1004): channel=frame.main_color
        sprite_color=o.color_rgb or (self.doc.palette.get(channel) if channel is not None else None)
        if frame: sprite=self.atlas.tinted_sprite(frame.frame,sprite,sprite_color)
        try:
            width=frame.sprite_width if frame and frame.sprite_width else 30.0
            height=frame.sprite_height if frame and frame.sprite_height else 30.0
        except (ImportError,AttributeError,TypeError): width=height=30.0
        angles=(0,90,180,270) if frame and frame.frame in _QUARTER_SPRITES else (0,)
        parts=[]
        for angle in angles:
            item=EditablePixmapItem(sprite,o); item.setOffset(-sprite.width()/2,-sprite.height()/2)
            item.setTransform(QTransform.fromScale(width/sprite.width()*o.scale_x,
                                                   height/sprite.height()*o.scale_y))
            item.setPos(o.x,-o.y); item.setRotation(o.rotation+angle)
            item.setToolTip(f"ID {o.object_id} · x={o.x:g} y={o.y:g} · groupes {o.groups}")
            item.setVisible(not any(group in self._video_preview_hidden_groups for group in o.groups))
            item.move_committed_callback=self.commit_move
            if frame and (frame.is_trigger or o.object_id==3032): item.configure_callback=self.configure_trigger
            scene.addItem(item); parts.append(item)
        for part in parts: part.linked_items=parts
    def load_background(self):
        path,_=QFileDialog.getOpenFileName(self,"Charger une image de fond","","Images (*.png *.jpg *.jpeg *.webp)")
        if not path:return
        pixmap=QPixmap(path)
        if pixmap.isNull(): QMessageBox.warning(self,"Image illisible","Impossible de charger cette image."); return
        self.background=pixmap; self.refresh(); self.statusBar().showMessage(f"Fond de prévisualisation chargé : {Path(path).name}")
    def clear_background(self):
        self.background=None; self.refresh(); self.statusBar().showMessage("Fond retiré")
    def analyze_beats(self):
        path,_=QFileDialog.getOpenFileName(self,"Choisir un fichier audio","","MP3 (*.mp3)")
        if not path:return
        dialog=QDialog(self); dialog.setWindowTitle("Analyse des beats"); dialog.setModal(True)
        dialog.setWindowFlag(Qt.WindowType.WindowCloseButtonHint,False)
        layout=QVBoxLayout(dialog)
        status=QLabel("Analyse du MP3 en cours…")
        layout.addWidget(status)
        form=QFormLayout()
        bpm_label=QLabel("—"); beats_label=QLabel("—")
        start_x=self.dec(0); units_per_second=self.dec(300)
        y_position=self.dec(0)
        trigger_choice=QComboBox()
        from gmdkit import Object
        for object_id in sorted(Object.get_frame_ids()):
            frame=Object.get_frame(object_id)
            if frame is None or not frame.is_trigger or object_id==31:continue
            trigger_choice.addItem(f"{trigger_display_name(object_id,frame.frame)} (ID {object_id})",object_id)
        form.addRow("Tempo détecté",bpm_label); form.addRow("Beats repérés",beats_label)
        form.addRow("Trigger à placer",trigger_choice)
        form.addRow("X au début du morceau",start_x)
        form.addRow("Y des triggers",y_position)
        form.addRow("Avancement du niveau (unités/s)",units_per_second)
        layout.addLayout(form)
        help_label=QLabel("Applique pour placer le trigger choisi à chaque beat et afficher les repères dans la grille.")
        help_label.setWordWrap(True); layout.addWidget(help_label)
        buttons=QDialogButtonBox(QDialogButtonBox.StandardButton.Cancel|QDialogButtonBox.StandardButton.Apply)
        cancel_button=buttons.button(QDialogButtonBox.StandardButton.Cancel)
        apply_button=buttons.button(QDialogButtonBox.StandardButton.Apply)
        cancel_button.setEnabled(False); apply_button.setEnabled(False)
        buttons.rejected.connect(dialog.reject); apply_button.clicked.connect(dialog.accept)
        layout.addWidget(buttons)
        result=[]
        worker=BeatAnalysisWorker(path,self)
        def analysis_done(analysis: BeatAnalysis):
            result.append(analysis)
            bpm_label.setText(f"{analysis.bpm:.1f} BPM")
            beats_label.setText(str(len(analysis.beat_times)))
            status.setText(f"Analyse terminée · {analysis.duration:.1f} secondes")
            cancel_button.setEnabled(True); apply_button.setEnabled(True)
        def analysis_failed(message):
            status.setText(f"Échec : {message}")
            cancel_button.setEnabled(True)
        worker.result_ready.connect(analysis_done); worker.failed.connect(analysis_failed)
        worker.start(); dialog.exec()
        worker.wait(); worker.deleteLater()
        if dialog.result()!=QDialog.DialogCode.Accepted or not result:return
        analysis=result[0]
        beat_positions=[start_x.value()+time*units_per_second.value() for time in analysis.beat_times]
        trigger_id=int(trigger_choice.currentData())
        added=[GDObject(trigger_id,x,y_position.value()) for x in beat_positions]
        self.push_add_objects(added,"Créer des triggers sur les beats",select=False)
        self.view.beat_guides=beat_positions
        self.view.viewport().update()
        self.statusBar().showMessage(
            f"{len(added)} triggers ID {trigger_id} placés sur les beats à {analysis.bpm:.1f} BPM")
    def import_video_as_blocks(self):
        path,_=QFileDialog.getOpenFileName(
            self,"Choisir un GIF ou une vidéo","",
            "GIF/vidéos (*.gif *.mp4 *.mkv *.mov *.webm *.avi);;Tous les fichiers (*)")
        if not path:return
        if self.doc.backend is None:
            QMessageBox.information(self,"Aucun niveau","Crée ou ouvre un niveau avant d’importer une animation.")
            return
        dialog=QDialog(self); dialog.setWindowTitle("Convertir en animation de blocs")
        form=QFormLayout(dialog)
        width=QSpinBox(); width.setRange(4,48); width.setValue(24)
        height=QSpinBox(); height.setRange(4,32); height.setValue(14)
        fps=QDoubleSpinBox(); fps.setRange(1,12); fps.setDecimals(1); fps.setValue(6)
        duration=QDoubleSpinBox(); duration.setRange(.5,20); duration.setDecimals(1); duration.setValue(5)
        start_x=self.dec(600); center_y=self.dec(0); scroll_speed=self.dec(300)
        for label,widget in (("Largeur (blocs)",width),("Hauteur (blocs)",height),
                             ("Images par seconde",fps),("Durée (secondes)",duration),
                             ("X du centre de départ",start_x),("Y du centre de l’image",center_y),
                             ("Défilement (unités/s)",scroll_speed)):
            form.addRow(label,widget)
        note=QLabel("Les frames deviennent des blocs colorés et des Toggle triggers les affichent successivement. L’image suit le défilement du niveau.")
        note.setWordWrap(True); form.addRow(note)
        buttons=QDialogButtonBox(QDialogButtonBox.StandardButton.Cancel|QDialogButtonBox.StandardButton.Ok)
        buttons.accepted.connect(dialog.accept); buttons.rejected.connect(dialog.reject); form.addRow(buttons)
        if dialog.exec()!=QDialog.DialogCode.Accepted:return
        try:
            frames=extract_frames(path,width.value(),height.value(),fps.value(),duration.value())
            unique_frames=[]; frame_times=[]
            for index,frame in enumerate(frames):
                if unique_frames and (frame==unique_frames[-1]).all():continue
                unique_frames.append(frame); frame_times.append(index/fps.value())
            estimate=len(unique_frames)*width.value()*height.value()
            if estimate>20000:
                QMessageBox.warning(self,"Animation trop volumineuse",
                    f"Cette animation demanderait environ {estimate:,} blocs. Réduis la résolution, la durée ou les images/s pour rester sous 20 000 blocs.")
                return
            groups=self.available_group_ids(len(unique_frames))
            from gmdkit import Object
            from gmdkit.models.interfaces import ToggleTrigger
            added=[]; color_cache={}
            initial_toggle_x=start_x.value()-30
            for frame_index,(frame,frame_time,group_id) in enumerate(zip(unique_frames,frame_times,groups)):
                center_x=start_x.value()+frame_time*scroll_speed.value()
                left=center_x-width.value()*15
                top=center_y.value()+height.value()*15
                for py in range(height.value()):
                    for px in range(width.value()):
                        rgb=tuple(int(value) for value in frame[py,px])
                        channel=color_cache.get(rgb)
                        if channel is None:
                            channel=self._nearest_color_channel(rgb); color_cache[rgb]=channel
                        added.append(GDObject(1,left+px*30,top-py*30,
                                              color_1=channel,groups=[group_id]))
                if frame_index==0:continue
                if frame_index==1:
                    for hidden_group in groups[1:]:
                        raw=Object.from_editor(1049,initial_toggle_x,center_y.value())
                        toggle=raw.require_interface(ToggleTrigger)
                        toggle.group_id=hidden_group; toggle.activate_group=False
                        added.append(GDObject(1049,initial_toggle_x,center_y.value(),raw=raw))
                event_x=start_x.value()+frame_time*scroll_speed.value()
                for target_group,activate in ((groups[frame_index-1],False),(group_id,True)):
                    raw=Object.from_editor(1049,event_x,center_y.value())
                    toggle=raw.require_interface(ToggleTrigger)
                    toggle.group_id=target_group; toggle.activate_group=activate
                    added.append(GDObject(1049,event_x,center_y.value(),raw=raw))
            self._video_preview_hidden_groups=set(groups[1:])
            self.push_add_objects(added,"Importer une animation en blocs",select=False)
        except Exception as exc:
            QMessageBox.warning(self,"Import vidéo impossible",str(exc))
            return
        self.statusBar().showMessage(
            f"Animation importée : {len(unique_frames)} frames, {len(added)} objets · "
            "les Toggle triggers alternent les images pendant le défilement")
    def clear_beat_guides(self):
        self.view.beat_guides.clear(); self.view.viewport().update()
        self.statusBar().showMessage("Repères de beat effacés")
    def delete_selected(self):
        selected=self.view.scene().selectedItems()
        removed={id(getattr(item,"gd_object",None)) for item in selected}
        removed.discard(id(None))
        if not removed: return
        doomed=[obj for obj in self.doc.objects if id(obj) in removed]
        self.push_remove_objects(doomed,"Supprimer la sélection")
        self.statusBar().showMessage(f"{len(doomed)} objet(s) supprimé(s) · Ctrl+Z pour annuler")
    def clean(self):
        before=list(self.doc.objects)
        candidate=list(before); n=remove_duplicates(candidate); kept={id(obj) for obj in candidate}
        removed=[obj for obj in before if id(obj) not in kept]
        self.push_remove_objects(removed,"Nettoyer les doublons")
        QMessageBox.information(self,"Nettoyage",f"{n} doublon(s) supprimé(s).")
    def make_cascade(self):
        if self.doc.backend is None: QMessageBox.warning(self,"Aucun niveau","Ouvre d'abord un niveau."); return
        try:
            # Série à pas fixe, jusqu'à la fin ou la quantité demandée.
            added=cascade(int(self.kind.currentData()),self.start.value(),self.end.value(),self.step.value(),self.group.value(),self.count.value())
            self.push_add_objects(added,"Générer une cascade"); self.statusBar().showMessage(f"{len(added)} triggers créés")
        except Exception as e: QMessageBox.warning(self,"Paramètres invalides",str(e))
    def import_image(self):
        if self.doc.backend is None: QMessageBox.warning(self,"Aucun niveau","Ouvre d'abord un niveau."); return
        path,_=QFileDialog.getOpenFileName(self,"Importer une image ou un résultat Geometrize","",
                                           "Images et Geometrize (*.png *.json);;PNG (*.png);;Geometrize JSON (*.json)")
        if not path:return
        if Path(path).suffix.lower()==".json":
            self.import_geometrize_json(path)
            return
        choice=QDialog(self); choice.setWindowTitle("Convertir l’image")
        choice_layout=QVBoxLayout(choice)
        choice_layout.addWidget(QLabel("Choisis comment transformer cette image en objets Geometry Dash."))
        self._image_mode=QComboBox(); self._image_mode.addItem("Formes Geometrize", "geometrize")
        self._image_mode.addItem("Blocs pixel", "pixels"); choice_layout.addWidget(self._image_mode)
        choice_buttons=QHBoxLayout(); convert_button=QPushButton("Continuer")
        cancel_button=QPushButton("Annuler"); choice_buttons.addWidget(cancel_button)
        choice_buttons.addStretch(1); choice_buttons.addWidget(convert_button); choice_layout.addLayout(choice_buttons)
        convert_button.clicked.connect(choice.accept); cancel_button.clicked.connect(choice.reject)
        if choice.exec()!=QDialog.DialogCode.Accepted: return
        if self._image_mode.currentData()=="geometrize":
            self.geometrize_image(path); return
        image=QPixmap(path).toImage().convertToFormat(QImage.Format.Format_RGBA8888)
        image=image.scaled(80,80,Qt.AspectRatioMode.KeepAspectRatio,Qt.TransformationMode.SmoothTransformation); added=[]
        for y in range(image.height()):
            for x in range(image.width()):
                if image.pixelColor(x,y).alpha()<32: continue
                # ID 1 est un bloc plein. 914 correspond au texte/start position,
                # ce qui expliquait les marqueurs StartPos observés à l'import.
                rgb=image.pixelColor(x,y).toRgb()
                channel=self._nearest_color_channel((rgb.red(),rgb.green(),rgb.blue()))
                added.append(GDObject(1,x*30,-y*30,color_1=channel))
        self.push_add_objects(added,"Importer une image en blocs",select=False)
        QMessageBox.information(self,"Image convertie",f"{len(added)} blocs ajoutés. Les couleurs sont rapprochées des canaux déjà présents dans le niveau.")

    def _nearest_color_channel(self, rgb):
        if not self.doc.palette:
            return 1
        return min(self.doc.palette, key=lambda channel: sum((a-b)**2 for a,b in zip(rgb,self.doc.palette[channel])))

    def selected_anchor(self):
        anchors=[]
        for item in self.view.scene().selectedItems():
            obj=getattr(item,"gd_object",None)
            if obj is not None and all(obj is not old for old in anchors): anchors.append(obj)
        return anchors[0] if len(anchors)==1 else None

    def geometrize_image(self,image_path):
        """Exécute le moteur Geometrize en tâche de fond puis importe ses formes."""
        anchor=self.selected_anchor()
        if anchor is None:
            QMessageBox.information(self,"Point d’ancrage",
                "Sélectionne un seul objet dans le niveau. Il servira de coin inférieur gauche de l’image.")
            return
        binary=Path(__file__).resolve().parents[2]/"tools"/"geometrize_lib_example"
        if not binary.is_file():
            installed=shutil.which("geometrize_lib_example")
            binary=Path(installed) if installed else binary
        if not binary.is_file():
            QMessageBox.warning(self,"Moteur Geometrize absent",
                "Le moteur n’est pas encore compilé. Lance scripts/setup_geometrize.sh dans le dossier du projet.\n"
                "Dépendances Debian/Ubuntu : sudo apt install build-essential qt5-qmake qtbase5-dev git")
            return
        settings=QDialog(self); settings.setWindowTitle("Qualité Geometrize")
        layout=QVBoxLayout(settings)
        layout.addWidget(QLabel("Plus de formes donnent généralement plus de détails et demandent plus de temps."))
        limit=QCheckBox("Limiter le nombre de formes")
        limit.setChecked(True); layout.addWidget(limit)
        shape_count=QSpinBox(); shape_count.setRange(20,5000); shape_count.setValue(300)
        shape_count.setSingleStep(50); shape_count.setEnabled(True); layout.addWidget(shape_count)
        limit.toggled.connect(shape_count.setEnabled)
        buttons=QHBoxLayout(); start_button=QPushButton("Continuer")
        cancel_button=QPushButton("Annuler"); buttons.addWidget(cancel_button)
        buttons.addStretch(1); buttons.addWidget(start_button); layout.addLayout(buttons)
        start_button.clicked.connect(settings.accept); cancel_button.clicked.connect(settings.reject)
        if settings.exec()!=QDialog.DialogCode.Accepted:return
        count=shape_count.value() if limit.isChecked() else None
        # Le moteur échoue parfois sur de grandes images : une copie de travail
        # limitée à 160 px garde le traitement léger sans toucher au fichier source.
        source=QImage(str(image_path))
        if source.isNull():
            QMessageBox.warning(self,"Image illisible","Qt n’a pas pu ouvrir cette image PNG.")
            return
        source=source.scaled(160,160,Qt.AspectRatioMode.KeepAspectRatio,
                             Qt.TransformationMode.SmoothTransformation)
        image_temp=tempfile.NamedTemporaryFile(prefix="gdlevelforge-geometrize-",suffix=".png",delete=False)
        image_temp.close(); self._geometrize_image_path=image_temp.name
        if not source.save(image_temp.name,"PNG"):
            Path(image_temp.name).unlink(missing_ok=True); self._geometrize_image_path=None
            QMessageBox.warning(self,"Image illisible","Impossible de préparer l’image pour Geometrize.")
            return
        temporary=tempfile.NamedTemporaryFile(prefix="gdlevelforge-geometrize-",suffix=".json",delete=False)
        temporary.close(); self._geometrize_json_path=temporary.name
        process=QProcess(self); self._geometrize_process=process
        process.finished.connect(self.geometrize_finished)
        process.errorOccurred.connect(self.geometrize_error)
        process.setProgram(str(binary))
        # Reprendre la syntaxe des exemples officiels. On omet -a : ce binaire
        # déclare l'opacité en uint8_t, dont le parseur peut mal lire "255".
        arguments=["-i",image_temp.name,"-o",temporary.name,"-t","ellipse"]
        if count is not None: arguments.extend(["-s",str(count)])
        arguments.extend(["-c","160","-m","40"])
        process.setArguments(arguments)
        self.statusBar().showMessage(f"Geometrize travaille sur {Path(image_path).name}…")
        process.start()

    def geometrize_finished(self,exit_code,exit_status):
        process=self._geometrize_process
        stderr=bytes(process.readAllStandardError()).decode("utf-8",errors="replace") if process else ""
        stdout=bytes(process.readAllStandardOutput()).decode("utf-8",errors="replace") if process else ""
        diagnostics="\n".join(part.strip() for part in (stderr,stdout) if part.strip())
        output_path=self._geometrize_json_path
        image_path=self._geometrize_image_path
        self._geometrize_process=None; self._geometrize_json_path=None
        self._geometrize_image_path=None
        if exit_code!=0 or not output_path or not Path(output_path).is_file():
            if output_path: Path(output_path).unlink(missing_ok=True)
            if image_path: Path(image_path).unlink(missing_ok=True)
            QMessageBox.warning(self,"Échec Geometrize",
                diagnostics or f"Le moteur a terminé avec le code {exit_code}. Vérifie que le PNG est valide et que le moteur Geometrize a été compilé correctement.")
            self.statusBar().showMessage("Conversion Geometrize échouée")
            return
        try:
            self.import_geometrize_json(output_path)
        finally:
            Path(output_path).unlink(missing_ok=True)
            if image_path: Path(image_path).unlink(missing_ok=True)

    def geometrize_error(self,error):
        if error!=QProcess.ProcessError.FailedToStart:return
        output_path=self._geometrize_json_path
        image_path=self._geometrize_image_path
        self._geometrize_process=None; self._geometrize_json_path=None
        self._geometrize_image_path=None
        if output_path: Path(output_path).unlink(missing_ok=True)
        if image_path: Path(image_path).unlink(missing_ok=True)
        QMessageBox.warning(self,"Impossible de lancer Geometrize",
                            "Vérifie que tools/geometrize_lib_example existe et peut être exécuté.")

    def import_geometrize_json(self,path):
        """Importe les ellipses exportées par Geometrize/Geometrize2GD."""
        from gmdkit import Object
        from gmdkit.models import interfaces
        from gmdkit.models.prop.color import HSV
        try:
            document=json.loads(Path(path).read_text(encoding="utf-8"))
            shapes=document.get("shapes") if isinstance(document,dict) else document
            if not isinstance(shapes,list): raise ValueError("le JSON ne contient pas de tableau 'shapes'")
        except (OSError,UnicodeError,json.JSONDecodeError,ValueError) as exc:
            QMessageBox.warning(self,"JSON Geometrize invalide",str(exc)); return
        anchor=self.selected_anchor()
        if anchor is None:
            QMessageBox.information(self,"Point d’ancrage","Sélectionne exactement un objet dans le niveau : il servira de coin inférieur gauche de l’image.")
            return
        added=[]; accepted_types={3,4,5,8,16,32}
        for shape in shapes:
            try:
                shape_type=int(shape.get("type",-1)); score=float(shape.get("score",0))
                data=shape["data"]; color=shape["color"]
                if shape_type not in accepted_types or score<=0 or len(data)<4 or len(color)<3: continue
                px,py=float(data[0]),float(data[1])
                sx=float(data[2]) / 4 * .16
                sy=float(data[3]) / 4 * .16 if len(data)>3 else sx
                rotation=-float(data[4]) if len(data)>4 else 0.0
                rgb=tuple(max(0,min(255,round(float(value)))) for value in color[:3])
                hue,saturation,value=colorsys.rgb_to_hsv(*(component/255 for component in rgb))
                hsv=HSV(hue*360,saturation,value,True,True)
                x=anchor.x+px; y=anchor.y-py
                # gmdkit ne fournit pas Object.default(); from_editor() crée
                # un objet avec les propriétés d'édition attendues.
                raw=Object.from_editor(497,x,y)
                base=raw.require_interface(interfaces.BaseObject)
                base.x=x; base.y=y; base.scale_x=sx; base.scale_y=sy
                base.rotation=rotation; base.color_1=1010; base.color_2=1010
                base.hsv_enabled_1=True; base.hsv_enabled_2=True
                base.hsv_1=hsv; base.hsv_2=hsv
                added.append(GDObject(497,x,y,rotation=rotation,scale=min(sx,sy),
                                      scale_x=sx,scale_y=sy,color_1=1010,color_2=1010,
                                      color_rgb=rgb,z_layer=anchor.z_layer,raw=raw))
            except (KeyError,TypeError,ValueError,IndexError,AttributeError):
                continue
        if not added:
            QMessageBox.information(self,"Aucune forme importable",
                                    "Aucune forme prise en charge. Geometrize2GD accepte les formes de type cercle/ellipse dont le score est positif.")
            return
        if len(added)>5000 and QMessageBox.question(self,"Import volumineux",
                f"Le JSON va ajouter {len(added)} objets. Continuer ?")!=QMessageBox.StandardButton.Yes:
            return
        self.push_add_objects(added,"Importer des formes Geometrize",select=False)
        self.statusBar().showMessage(f"{len(added)} formes Geometrize ajoutées autour de l’objet sélectionné")
        QMessageBox.information(self,"Import Geometrize",f"{len(added)} formes ajoutées. Les formes sont des ellipses Geometry Dash colorées.")

def main():
    app=QApplication(sys.argv); app.setStyle("Fusion"); win=MainWindow(); win.show(); sys.exit(app.exec())
if __name__=="__main__": main()

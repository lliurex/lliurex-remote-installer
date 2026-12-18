import gi
gi.require_version('Gtk', '3.0')
from gi.repository import Gtk, Gdk, Gio, GLib

import copy
import datetime
import gettext
import threading

import Core
import Dialog

gettext.textdomain('lliurex-remote-installer-gui')
_=gettext.gettext

RSRC="./"


class HomeEraserBox(Gtk.Box):
	
	#Campo de la variable N4D: 'home-eraser':{'datetime':'15-12-2026 19:51','groups':['students','admins','cache']}
	#Sin nada programado: 'home-eraser':{'datetime':'0','groups':[]}
	KEY="home-eraser"
	NO_DATE="0"
	
	def __init__(self):
		
		Gtk.Box.__init__(self,orientation=Gtk.Orientation.VERTICAL)
		
		self.core=Core.Core.get_core()
		
		builder=Gtk.Builder()
		builder.set_translation_domain('lliurex-remote-installer-gui')
		ui_path=RSRC + "lliurex-remote-installer.ui"
		builder.add_from_file(ui_path)
		
		self.main_box=builder.get_object("home_eraser_data_box")
		self.current_box=builder.get_object("home_eraser_current_box")
		self.date_label=builder.get_object("home_eraser_date_label")
		self.package_label=builder.get_object("package_label_home_eraser")
		self.apply_button=builder.get_object("apply_home_eraser_button")
		
		#Cada check va asociado a su grupo
		self.checks={
			"students":builder.get_object("home_eraser_students_check"),
			"teachers":builder.get_object("home_eraser_teachers_check"),
			"admins":builder.get_object("home_eraser_admins_check"),
			#No es un grupo: borra las carpetas .cache de todos los homes del cliente
			"cache":builder.get_object("home_eraser_cache_check")
		}
		
		self.pack_start(self.main_box,True,True,0)
		
		self.loading=False
		self.thread=threading.Thread()
		self.thread_ret=None
		
		self.connect_signals()
		self.set_css_info()
		
	#def __init__
	
	
	def set_css_info(self):
		
		self.style_provider=Gtk.CssProvider()
		f=Gio.File.new_for_path("lliurex-remote-installer.css")
		self.style_provider.load_from_file(f)
		Gtk.StyleContext.add_provider_for_screen(Gdk.Screen.get_default(),self.style_provider,Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
		self.package_label.set_name("OPTION_LABEL")
		self.current_box.set_name("PKG_BOX")
		for check in self.checks.values():
			check.set_name("OPTION_CHECK")
		
	#def set_css_info
	
	
	def connect_signals(self):
		
		for check in self.checks.values():
			check.connect("toggled",self.check_toggled)
		self.apply_button.connect("clicked",self.apply_button_clicked)
		
	#def connect_signals
	
	
	def set_info(self,info):
		
		#Carga en el panel lo que hay guardado en la variable N4D
		self.core.var=info
		
		#Si el servidor aun no tiene el campo, se trabaja como si no hubiera nada programado
		stored=self.core.var.get(self.KEY) or {}
		groups=[group for group in self.checks if group in (stored.get("groups") or [])]
		date=stored.get("datetime") or self.NO_DATE
		self.core.var[self.KEY]={"datetime":date,"groups":groups}
		self.core.current_var=copy.deepcopy(self.core.var)
		
		self.loading=True
		for group,check in self.checks.items():
			check.set_active(group in groups)
		self.loading=False
		
		#La fecha solo se muestra si hay un borrado programado
		if len(groups)>0:
			self.date_label.set_text(_("Home erase scheduled on: %s")%date)
			self.current_box.show()
		else:
			self.date_label.set_text("")
			self.current_box.hide()
		
		self.update_apply_button()
		
	#def set_info
	
	
	def get_selected_groups(self):
		
		#Devuelve, por ejemplo, ["students","admins"]
		return [group for group,check in self.checks.items() if check.get_active()]
		
	#def get_selected_groups
	
	
	def check_toggled(self,widget):
		
		if self.loading:
			return
		
		self.core.current_var[self.KEY]["groups"]=self.get_selected_groups()
		self.update_apply_button()
		
	#def check_toggled
	
	
	def update_apply_button(self):
		
		#Con grupos marcados se puede programar (o volver a programar con fecha nueva).
		#Sin grupos solo tiene sentido aplicar si hay que anular lo que estaba programado.
		self.apply_button.set_sensitive(len(self.get_selected_groups())>0 or self.check_changes())
		
	#def update_apply_button
	
	
	def check_changes(self):
		
		if self.core.current_var==None:
			return False
		return self.core.current_var != self.core.var
		
	#def check_changes
	
	
	# #### APPLY ################### #
	
	
	def apply_button_clicked(self,widget):
		
		groups=self.get_selected_groups()
		date=self.NO_DATE
		
		if len(groups)>0:
			if not self.confirm_dialog(groups):
				return
			date=datetime.datetime.now().strftime("%d-%m-%Y %H:%M")
		
		new_var=copy.deepcopy(self.core.current_var)
		new_var[self.KEY]={"datetime":date,"groups":groups}
		
		self.thread_ret=False
		self.thread=threading.Thread(target=self.apply_changes_thread,args=(new_var,))
		self.thread.daemon=True
		self.thread.start()
		
		dialog=Dialog.ApplyingChangesDialog(self.core.lri.main_window,title="Lliurex Remote Installer",msg=_("Applying changes..."))
		dialog.show()
		GLib.timeout_add(500,self.check_apply_thread,dialog,new_var)
		
	#def apply_button_clicked
	
	
	def apply_changes_thread(self,new_var):
		
		self.thread_ret=self.core.n4d.set_variable(new_var)
		
	#def apply_changes_thread
	
	
	def check_apply_thread(self,dialog,new_var):
		
		if self.thread.is_alive():
			return True
		
		dialog.destroy()
		
		if self.thread_ret:
			self.set_info(new_var)
		else:
			#No se ha guardado: los cambios siguen pendientes en el panel
			d=Dialog.ErrorDialog(self.core.lri.main_window,"Home Eraser",_("The changes could not be saved on the server."))
			d.run()
			d.destroy()
		
		return False
		
	#def check_apply_thread
	
	
	# #######  DIALOGS  ###############
	
	
	def confirm_dialog(self,groups):
		
		names="\n".join([self.checks[group].get_label() for group in groups])
		dialog=Dialog.QuestionDialog(self.core.lri.main_window,"Home Eraser",_("You are going to schedule the erase of the homes of:\n\n%s\n\nDo you want to continue?")%names)
		response=dialog.run()
		dialog.destroy()
		
		return response==Gtk.ResponseType.OK
		
	#def confirm_dialog
	
	
	def changes_detected_dialog(self):
		
		dialog=Dialog.QuestionDialog(self.core.lri.main_window,_("Changes detected"),_("There are unsaved changes. Do you want to discard them?"))
		response=dialog.run()
		dialog.destroy()
		
		return response==Gtk.ResponseType.OK
		
	#def changes_detected_dialog
	
	
#class HomeEraserBox

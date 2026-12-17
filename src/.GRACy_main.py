

try:
	import Tkinter as tk
except ImportError:
	import tkinter as tk

try:
	import ttk
	py3 = False
except ImportError:
	import tkinter.ttk as ttk
	py3 = True

from PIL import ImageTk, Image
import sys
from tkinter import font as tkFont
import os

# GRACy's bundled conda bins must be on PATH before any tool runs (issue #33): tools are
# invoked by absolute path, but wrappers such as varscan shell out to a bare `java`
# internally. Setting it here means every module launched below inherits it.
# `installationDirectory` is defined by the header install.sh prepends to GRACy.py.
sys.path.insert(0, os.path.join(installationDirectory, "src", "scripts", "utils"))
from toolpath import ensure_tool_path
from launcher import ModuleLauncher, MODULES, LaunchError, layout
# The window scales as a whole on high-DPI displays (#108); the modules scale themselves.
import uiscale
from tkinter import messagebox

ensure_tool_path(installationDirectory)


def vp_start_gui():
	'''Starting point when module is the main routine.'''
	global val, w, root

	root = tk.Tk()



	top = Toplevel1 (root)
	root.mainloop()



def create_Toplevel1(root, *args, **kwargs):

	'''Starting point when module is imported by another program.'''
	global w, w_win, rt
	rt = root
	w = tk.Toplevel (root)
	VirHosFilt_support.set_Tk_var()
	top = Toplevel1 (w)
	VirHosFilt_support.init(w, top, *args, **kwargs)
	return (w, top)

def destroy_Toplevel1():
	global w
	w.destroy()
	w = None

class Toplevel1:
	def __init__(self, top=None):

		# Modules start without a shell (#16): an install path with a space used to break every button.
		modules = ModuleLauncher(installationDirectory)

		def launch(name):
			try:
				modules.launch(MODULES[name])
			except LaunchError as exc:
				messagebox.showerror("GRACy", str(exc))

		def reapModules():
			modules.reap()   # collect closed modules, so they don't linger as zombies
			top.after(5000, reapModules)

		top.after(5000, reapModules)

		'''This class configures and populates the toplevel window.
		   top is the toplevel containing window.'''
		_bgcolor = '#d9d9d9'  # X11 color: 'gray85'
		_fgcolor = '#000000'  # X11 color: 'black'
		_compcolor = '#d9d9d9' # X11 color: 'gray85'
		_ana1color = '#d9d9d9' # X11 color: 'gray85'
		_ana2color = '#ececec' # Closest X11 color: 'gray92'
		self.style = ttk.Style()
		if sys.platform == "win32":
			self.style.theme_use('winnative')
		self.style.configure('.',background=_bgcolor)
		self.style.configure('.',foreground=_fgcolor)
		self.style.configure('.',font="TkDefaultFont")
		self.style.map('.',background=
			[('selected', _compcolor), ('active',_ana2color)])

		# One factor for the window, its buttons, icons and Tk's text (#108): GRACY_SCALE, else the
		# desktop's display scaling (Xft.dpi / 96), else 1. At 1 it is the layout GRACy always had.
		factor = uiscale.scale_factor(os.environ, uiscale.read_xft_dpi)
		top.tk.call("tk", "scaling", factor * 96.0 / 72.0)
		scaled = layout(factor)
		icons = installationDirectory + "src/GUI/IconsFinal/"

		w, h = scaled["window"]
		ws = root.winfo_screenwidth() # width of the screen
		hs = root.winfo_screenheight() # height of the screen

		x = (ws/2) - (w/2)
		y = (hs/2) - (h/2)

		top.geometry('%dx%d+%d+%d' % (w, h, x, y))
		top.title("GRACy-NG")
		top.configure(highlightcolor="black",background="white")

		def scaledIcon(icon, size):
			return ImageTk.PhotoImage(Image.open(icons + icon).resize((size, size), Image.LANCZOS))

		for module, icon, x, y, size in scaled["tiles"]:
			photo = scaledIcon(icon, size)
			button = tk.Button(top, compound=tk.TOP, height=size, width=size, image=photo,
				command=lambda module=module: launch(module))
			button.place(x=x, y=y)
			button.image = photo

		icon, x, y, size = scaled["logo"]
		photo = scaledIcon(icon, size)
		logoLabel = tk.Label(top, compound=tk.TOP, height=size, width=size, image=photo, borderwidth=0, highlightthickness=0)
		logoLabel.place(x=x, y=y)
		logoLabel.image = photo
	



if __name__ == '__main__':
	vp_start_gui()

import os
import shutil
import platform
import string
import threading
import tkinter as tk
from tkinter import scrolledtext, messagebox, ttk
from ftplib import FTP
import subprocess
import time
import sys

# --- BLOQUE DE REPARACIÓN DE RUTAS ---
# Añadimos manualmente las rutas donde 'apt' suele instalar las cosas
rutas_sistema = [
    '/usr/lib/python3/dist-packages',
    '/usr/local/lib/python3.10/dist-packages', # Ajusta según tu versión si es necesario
    os.path.expanduser("~/.local/lib/python3.10/site-packages")
]
for r in rutas_sistema:
    if r not in sys.path:
        sys.path.append(r)

# --- CARGA DE LIBRERÍAS (SFTP) ---
try:
    import paramiko
    import stat
    LIBRERIAS_OK = True
except ImportError:
    LIBRERIAS_OK = False

class BuscadorUniversalV8:
    def __init__(self, root):
        self.root = root
        self.root.title("Buscador Pro: Local vs SFTP/FTP")
        self.root.geometry("850x750")
        self.root.configure(bg="#f5f5f5")
        
        self.detener_busqueda = threading.Event()
        self.archivos_copiados = 0
        self.ultimo_destino = ""
        
        self.setup_ui()
        
        # Aviso si falta la librería al arrancar
        if not LIBRERIAS_OK:
            messagebox.showwarning("Aviso de Sistema", 
                "La librería 'paramiko' no se detecta.\nLa búsqueda SFTP no funcionará hasta que la instales.")

    def setup_ui(self):
        # --- CABECERA GLOBAL ---
        frame_header = tk.Frame(self.root, pady=15, bg="#f5f5f5")
        frame_header.pack(fill=tk.X)

        tk.Label(frame_header, text="PALABRA A BUSCAR:", font=("Arial", 11, "bold"), bg="#f5f5f5").pack()
        self.entry_palabra = tk.Entry(frame_header, width=45, font=("Arial", 12), justify='center')
        self.entry_palabra.pack(pady=5)

        # --- CONTENEDOR DE PESTAÑAS ---
        self.tabs = ttk.Notebook(self.root)
        self.tabs.pack(fill=tk.BOTH, padx=20, pady=10, expand=False)

        # Pestaña Local
        self.tab_local = tk.Frame(self.tabs, padx=15, pady=15)
        self.tabs.add(self.tab_local, text=" 💻 Búsqueda en este PC ")
        self.check_red = tk.BooleanVar(value=True)
        tk.Checkbutton(self.tab_local, text="Incluir unidades de red y compartidas", variable=self.check_red).pack(anchor="w")

        # Pestaña Remota
        self.tab_remoto = tk.Frame(self.tabs, padx=15, pady=15)
        self.tabs.add(self.tab_remoto, text=" 🌐 Servidor Remoto (SFTP/FTP) ")
        
        tk.Label(self.tab_remoto, text="Protocolo:").grid(row=0, column=0, sticky="e", pady=5)
        self.tipo_proto = tk.StringVar(value="SFTP")
        self.menu_proto = tk.OptionMenu(self.tab_remoto, self.tipo_proto, "SFTP", "FTP")
        self.menu_proto.grid(row=0, column=1, sticky="w")

        tk.Label(self.tab_remoto, text="Servidor (IP/Host):").grid(row=1, column=0, sticky="e")
        self.ent_host = tk.Entry(self.tab_remoto, width=30)
        self.ent_host.grid(row=1, column=1, padx=5, pady=5)

        tk.Label(self.tab_remoto, text="Puerto:").grid(row=1, column=2, sticky="e")
        self.ent_port = tk.Entry(self.tab_remoto, width=8)
        self.ent_port.grid(row=1, column=3, padx=5)

        tk.Label(self.tab_remoto, text="Usuario:").grid(row=2, column=0, sticky="e")
        self.ent_user = tk.Entry(self.tab_remoto, width=30)
        self.ent_user.grid(row=2, column=1, padx=5, pady=5)

        tk.Label(self.tab_remoto, text="Password:").grid(row=3, column=0, sticky="e")
        self.ent_pass = tk.Entry(self.tab_remoto, width=30, show="*")
        self.ent_pass.grid(row=3, column=1, padx=5, pady=5)

        # --- BOTONES Y LOGS ---
        frame_btns = tk.Frame(self.root, bg="#f5f5f5")
        frame_btns.pack(pady=5)

        self.btn_buscar = tk.Button(frame_btns, text="🚀 INICIAR BÚSQUEDA", bg="#27ae60", fg="white", font=("Arial", 10, "bold"), width=20, command=self.iniciar_hilo)
        self.btn_buscar.pack(side=tk.LEFT, padx=10)
        
        self.btn_parar = tk.Button(frame_btns, text="🛑 PARAR", bg="#c0392b", fg="white", font=("Arial", 10, "bold"), width=15, command=self.parar_proceso, state='disabled')
        self.btn_parar.pack(side=tk.LEFT, padx=10)

        self.txt_log = scrolledtext.ScrolledText(self.root, height=18, bg="#1e1e1e", fg="#00ff00", font=("Consolas", 9))
        self.txt_log.pack(fill=tk.BOTH, padx=20, pady=10, expand=True)

    def log(self, msg):
        self.txt_log.config(state='normal')
        self.txt_log.insert(tk.END, msg + "\n")
        self.txt_log.see(tk.END)
        self.txt_log.config(state='disabled')

    def abrir_carpeta(self, ruta):
        try:
            if platform.system() == "Windows":
                os.startfile(ruta)
            elif platform.system() == "Darwin":
                subprocess.Popen(["open", ruta])
            else:
                subprocess.Popen(["xdg-open", ruta])
        except Exception as e:
            messagebox.showerror("Error", f"No se pudo abrir la carpeta: {e}")

    def parar_proceso(self):
        self.detener_busqueda.set()
        self.log("\n[!] Deteniendo búsqueda...")

    def buscar_sftp_recursivo(self, sftp, remote_path, palabra, local_dest):
        if self.detener_busqueda.is_set(): return
        try:
            for entry in sftp.listdir_attr(remote_path):
                if self.detener_busqueda.is_set(): break
                full_path = (remote_path + "/" + entry.filename).replace("//", "/")
                if stat.S_ISDIR(entry.st_mode):
                    if entry.filename not in [".", ".."]:
                        self.buscar_sftp_recursivo(sftp, full_path, palabra, local_dest)
                else:
                    if palabra.lower() in entry.filename.lower():
                        self.log(f"[SFTP] Encontrado: {entry.filename}")
                        sftp.get(full_path, os.path.join(local_dest, f"sftp_{entry.filename}"))
                        self.archivos_copiados += 1
        except: pass

    def buscar_ftp_recursivo(self, ftp, palabra, destino):
        if self.detener_busqueda.is_set(): return
        try:
            items = []
            ftp.dir(items.append)
            for item in items:
                if self.detener_busqueda.is_set(): break
                partes = item.split()
                if len(partes) < 9: continue
                nombre = " ".join(partes[8:])
                if nombre in [".", ".."]: continue
                if item.lower().startswith('d'):
                    try:
                        ftp.cwd(nombre)
                        self.buscar_ftp_recursivo(ftp, palabra, destino)
                        ftp.cwd("..")
                    except: pass
                elif palabra.lower() in nombre.lower():
                    self.log(f"[FTP] Encontrado: {nombre}")
                    with open(os.path.join(destino, f"ftp_{nombre}"), 'wb') as f:
                        ftp.retrbinary(f"RETR {nombre}", f.write)
                    self.archivos_copiados += 1
        except: pass

    def iniciar_hilo(self):
        if not self.entry_palabra.get().strip():
            return messagebox.showwarning("Faltan datos", "Escribe una palabra clave.")
        
        self.detener_busqueda.clear()
        self.archivos_copiados = 0
        self.btn_buscar.config(state='disabled')
        self.btn_parar.config(state='normal')
        self.txt_log.config(state='normal')
        self.txt_log.delete(1.0, tk.END)
        self.txt_log.config(state='disabled')
        
        threading.Thread(target=self.proceso_principal, daemon=True).start()

    def proceso_principal(self):
        palabra = self.entry_palabra.get().strip()
        escritorio = os.path.join(os.path.expanduser("~"), "Desktop")
        if not os.path.exists(escritorio): escritorio = os.path.join(os.path.expanduser("~"), "Escritorio")
        destino = os.path.join(escritorio, "busquedas", palabra)
        os.makedirs(destino, exist_ok=True)
        self.ultimo_destino = destino

        pestaña_actual = self.tabs.index(self.tabs.select())

        if pestaña_actual == 0: # --- MODO LOCAL ---
            self.log("[*] Iniciando búsqueda LOCAL...")
            unidades = [f"{d}:\\" for d in string.ascii_uppercase if os.path.exists(f"{d}:\\")] if platform.system() == "Windows" else ["/"]
            for u in unidades:
                if self.detener_busqueda.is_set(): break
                self.log(f"-> Escaneando: {u}")
                for raiz, _, archivos in os.walk(u):
                    if self.detener_busqueda.is_set(): break
                    if destino in raiz: continue
                    for a in archivos:
                        if palabra.lower() in a.lower():
                            try:
                                shutil.copy2(os.path.join(raiz, a), os.path.join(destino, a))
                                self.archivos_copiados += 1
                                self.log(f"[LOCAL] Copiado: {a}")
                            except: pass
        else: # --- MODO REMOTO ---
            if not LIBRERIAS_OK and self.tipo_proto.get() == "SFTP":
                self.log("[!] ERROR: Librería Paramiko no instalada.")
                self.finalizar()
                return

            host = self.ent_host.get().strip().replace("sftp://", "").replace("ftp://", "").split(":")[0]
            try:
                port = int(self.ent_port.get().strip())
            except:
                port = 22 if self.tipo_proto.get() == "SFTP" else 21
            
            user = self.ent_user.get().strip()
            pwd = self.ent_pass.get().strip()

            if self.tipo_proto.get() == "SFTP":
                self.log(f"[*] Conectando SFTP a {host}...")
                try:
                    t = paramiko.Transport((host, port))
                    t.connect(username=user, password=pwd)
                    sftp = paramiko.SFTPClient.from_transport(t)
                    self.buscar_sftp_recursivo(sftp, ".", palabra, destino)
                    sftp.close()
                    t.close()
                except Exception as e: self.log(f"[ERROR]: {e}")
            else:
                self.log(f"[*] Conectando FTP a {host}...")
                try:
                    ftp = FTP()
                    ftp.connect(host, port)
                    ftp.login(user, pwd)
                    self.buscar_ftp_recursivo(ftp, palabra, destino)
                    ftp.quit()
                except Exception as e: self.log(f"[ERROR]: {e}")

        self.finalizar()

    def finalizar(self):
        self.log(f"\n[FIN] Archivos encontrados: {self.archivos_copiados}")
        self.btn_buscar.config(state='normal')
        self.btn_parar.config(state='disabled')
        
        if self.archivos_copiados > 0:
            if messagebox.askyesno("Éxito", f"Se encontraron {self.archivos_copiados} archivos.\n¿Abrir carpeta?"):
                self.abrir_carpeta(self.ultimo_destino)
        else:
            messagebox.showinfo("Fin", "No se encontró nada.")

if __name__ == "__main__":
    root = tk.Tk()
    app = BuscadorUniversalV8(root)
    root.mainloop()
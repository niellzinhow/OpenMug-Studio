import os
import sys
import customtkinter as ctk
from tkinter import filedialog, messagebox
from PIL import Image

from gui import theme as T
from gui.background import Wallpaper

def resource_path(relative_path):
    try:
        base_path = sys._MEIPASS
    except Exception:
        base_path = os.path.abspath(".")
    return os.path.join(base_path, relative_path)

class PreviewWindow(ctk.CTkToplevel):
    def __init__(self, master, a4_final_image, temp_dir, a4_width, a4_height):
        super().__init__(master)
        self.withdraw()

        self.title("Layout de Impressão (Prévia)")
        self.a4_final_image = a4_final_image
        self.temp_dir = temp_dir
        self.a4_width = a4_width
        self.a4_height = a4_height
        self._resize_job = None
        self._last_fit_box = (0, 0)
        self._lbl_paper = None

        try:
            self.iconbitmap(resource_path("OpenMug Studio.ico"))
        except Exception:
            pass

        # Tamanho normal seguro ancorado no mesmo monitor da janela principal (para maximizar
        # na tela certa em setups multi-monitor e restaurar com tamanho confortável se desmaximizar).
        # Obs.: não usamos transient(master) porque no Windows isso remove WS_MAXIMIZEBOX e faz
        # state('zoomed') ignorar a barra de tarefas (abrindo a janela maior que a área útil).
        try:
            px = master.winfo_rootx() + 40
            py = master.winfo_rooty() + 40
            self.geometry(f"960x680{px:+d}{py:+d}")
        except Exception:
            self.geometry("960x680")
        self.resizable(True, True)
        self.minsize(720, 520)

        # Define Fundo da janela (CMYK Midnight)
        self.configure(fg_color=T.BG_PREVIEW)

        # Papel de parede dinâmico (camada de fundo; deve existir antes dos demais widgets)
        self.wallpaper = Wallpaper(self)

        self._build_ui()

        self.bind("<Configure>", self._on_configure, add="+")
        self.bind("<Escape>", lambda e: self._close())
        self.protocol("WM_DELETE_WINDOW", self._close)

        # Exibe maximizada na área útil real da tela e traz para a frente
        self.update_idletasks()
        self._maximize_and_front()
        self.after(60, self._fit_preview_image)
        self.after(180, lambda: self._maximize_and_front(reapply_zoom=False))

    def _close(self):
        try:
            self.grab_release()
        except Exception:
            pass
        if self.winfo_exists():
            self.destroy()
        try:
            if self.master and self.master.winfo_exists():
                self.master.lift()
                self.master.focus_force()
        except Exception:
            pass

    def _maximize_and_front(self, reapply_zoom=True):
        if not self.winfo_exists():
            return
        self.deiconify()
        if reapply_zoom:
            if os.name == 'nt':
                self.state('zoomed')
            else:
                try:
                    self.attributes('-zoomed', True)
                except Exception:
                    try:
                        self.state('zoomed')
                    except Exception:
                        pass
        self.attributes("-topmost", True)
        self.lift()
        self.focus_force()
        try:
            self.grab_set()
        except Exception:
            pass
        self.after(150, lambda: self.winfo_exists() and self.attributes("-topmost", False))

    def _build_ui(self):
        # --- Barra inferior flutuante (cápsula) ---
        # Empacotada primeiro para reservar o espaço antes da folha.
        capsule = ctk.CTkFrame(self, fg_color=T.CAPSULE_BG, height=64, width=640, corner_radius=T.RADIUS_PILL_LG,
                               border_width=1, border_color=T.CAPSULE_BORDER)
        capsule.pack(side="bottom", pady=(0, 22))
        capsule.pack_propagate(False)
        self.wallpaper.register(capsule)

        # Botão Voltar (Retorna intacto para a tela inicial)
        btn_voltar = ctk.CTkButton(capsule, text="‹  Voltar", width=120, height=40, corner_radius=18,
                                   fg_color=T.CAPSULE_BACK, hover_color=T.SECONDARY_HOVER,
                                   text_color=T.TEXT_ON_SECONDARY, font=T.font(13, "bold"),
                                   command=self._close)
        btn_voltar.pack(side="left", padx=(12, 8), pady=12)

        # Botão Salvar PDF (abre diálogo do sistema)
        btn_save = ctk.CTkButton(capsule, text="Salvar PDF", width=140, height=40, corner_radius=18,
                                 fg_color=T.CAPSULE_SECONDARY, hover_color=T.SECONDARY_HOVER,
                                 text_color=T.TEXT_ON_SECONDARY, font=T.font(13, "bold"),
                                 command=self.save_pdf_dialog)
        btn_save.pack(side="right", padx=(8, 12), pady=12)

        # Botão Gerar PDF (Gera temp e abre)
        btn_generate = ctk.CTkButton(capsule, text="Gerar PDF", width=150, height=40, corner_radius=18,
                                     fg_color=T.ACCENT, hover_color=T.ACCENT_HOVER, text_color="#FFFFFF",
                                     font=T.font(13, "bold"),
                                     command=self.print_image)
        btn_generate.pack(side="right", padx=(8, 0), pady=12)

        # Sombra suave > borda fina > papel branco (acabamento premium contra o fundo escuro)
        # (sem contêiner "transparente": o CTk pintaria a cor da janela por cima do papel de parede)
        shadow = ctk.CTkFrame(self, fg_color=T.PAPER_SHADOW, corner_radius=6)
        shadow.pack(expand=True, pady=(18, 12))
        self.wallpaper.register(shadow)
        paper_border = ctk.CTkFrame(shadow, fg_color=T.PAPER_BORDER, corner_radius=2)
        paper_border.pack(padx=7, pady=7)

        # O CTkLabel com cor de fundo branca funciona visualmente como o papel físico A4 no centro;
        # a imagem é ajustada dinamicamente em _fit_preview_image() para caber em qualquer tela/DPI.
        self._lbl_paper = ctk.CTkLabel(paper_border, text="", fg_color="white", corner_radius=0)
        self._lbl_paper.pack(padx=1, pady=1)

    def _on_configure(self, event):
        if event.widget is not self:
            return
        if self._resize_job is not None:
            self.after_cancel(self._resize_job)
        self._resize_job = self.after(50, self._fit_preview_image)

    def _fit_preview_image(self):
        """Redimensiona a folha A4 para caber exatamente na área útil atual da janela (qualquer resolução/DPI)."""
        self._resize_job = None
        if not self.winfo_exists() or self._lbl_paper is None:
            return

        win_w = self.winfo_width()
        win_h = self.winfo_height()
        if win_w < 200 or win_h < 200:
            return

        try:
            scale = ctk.ScalingTracker.get_window_scaling(self) or 1.0
        except Exception:
            scale = 1.0

        # Converte o tamanho físico real da área cliente para pixels lógicos do CTk
        logical_w = win_w / scale
        logical_h = win_h / scale

        # Reserva espaço exato da cápsula inferior (64 + 22) + margens/sombra ao redor do papel (~54)
        avail_w = max(160, logical_w - 80)
        avail_h = max(160, logical_h - 144)

        ratio = min(avail_w / self.a4_width, avail_h / self.a4_height)
        disp_w = max(1, int(self.a4_width * ratio))
        disp_h = max(1, int(self.a4_height * ratio))

        phys_w = max(1, round(disp_w * scale))
        phys_h = max(1, round(disp_h * scale))
        if (phys_w, phys_h) == self._last_fit_box:
            return
        self._last_fit_box = (phys_w, phys_h)

        img_resized = self.a4_final_image.resize((phys_w, phys_h), Image.Resampling.LANCZOS)
        tk_image = ctk.CTkImage(light_image=img_resized, dark_image=img_resized, size=(disp_w, disp_h))
        self._lbl_paper.configure(image=tk_image)
        self._lbl_paper._preview_ref = tk_image

    def save_pdf_dialog(self):
        try:
            output_path = filedialog.asksaveasfilename(
                defaultextension=".pdf",
                initialfile="impressao_canecas.pdf",
                title="Salvar PDF como",
                filetypes=[("Arquivos PDF", "*.pdf"), ("Todos os arquivos", "*.*")]
            )
            if output_path:
                try:
                    self.a4_final_image.save(output_path, "PDF", resolution=300.0, save_all=True)
                    self._close()
                    messagebox.showinfo("Sucesso", f"PDF salvo com sucesso em:\n{output_path}")
                except PermissionError:
                    messagebox.showerror("Arquivo em Uso", "Não foi possível salvar! O arquivo PDF já está aberto em outro programa. Por favor, feche-o e tente novamente.")
        except Exception as e:
            messagebox.showerror("Erro ao Salvar", f"Ocorreu um erro ao salvar o PDF:\n{str(e)}")

    def print_image(self):
        try:
            output_path = os.path.join(self.temp_dir, "impressao_canecas.pdf")
            
            try:
                # Salva o arquivo final em formato PDF com a resolução correta para escala física
                self.a4_final_image.save(output_path, "PDF", resolution=300.0, save_all=True)
            except PermissionError:
                messagebox.showerror("Aviso: PDF em Uso", "O PDF anterior ainda está aberto no seu leitor (Acrobat, Edge, etc).\n\nPor favor, feche a aba do PDF antigo e clique em 'Gerar PDF' novamente.")
                return

            self._close()

            # Mostra as instruções essenciais para o usuário
            messagebox.showinfo(
                "Instruções de Impressão",
                "O arquivo PDF foi gerado e será aberto agora! Pressione Ctrl+P no seu leitor de PDF para imprimir. IMPORTANTE: Clique em 'Propriedades da Impressora' ou 'Imprimir usando a caixa de diálogo do sistema' e lembre-se de configurar: Papel Apresentação Premium Fosco, Sem Ajuste de Cor e Espelhar Imagem."
            )

            # Abre o PDF com o leitor padrão do sistema do usuário
            if os.name == 'nt':
                os.startfile(os.path.abspath(output_path))
            else:
                import subprocess
                if sys.platform == "darwin":
                    subprocess.call(["open", output_path])
                else:
                    subprocess.call(["xdg-open", output_path])
            
        except Exception as e:
            messagebox.showerror("Erro ao Gerar PDF", f"Ocorreu um erro ao gerar/abrir o PDF:\n{str(e)}")

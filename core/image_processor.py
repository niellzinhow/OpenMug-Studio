import os
from PIL import Image, ImageCms, ImageOps

class ImageProcessor:
    def __init__(self):
        # Resoluções Fixas (300 DPI)
        self.a4_width = 2480
        self.a4_height = 3508
        self.mug_width = 2362  # Reduzido para 20cm garantindo margens laterais seguras
        self.mug_height = 1122
        self.dual_side_gap = 20  # Meia-folga mínima no centro (garante >= 40 px entre os dois lados)

    @staticmethod
    def _open_rgb(img_path):
        """Abre a imagem em RGB, compondo transparência sobre fundo branco (ideal para sublimação)."""
        with Image.open(img_path) as img:
            if img.mode in ("RGBA", "LA") or (img.mode == "P" and "transparency" in img.info):
                rgba = img.convert("RGBA")
                bg = Image.new("RGB", rgba.size, "white")
                bg.paste(rgba, mask=rgba.split()[3])
                return bg
            if img.mode != "RGB":
                return img.convert("RGB")
            return img.copy()

    def _paste_dual_sides(self, a4_image, data, x_offset, y_offset):
        """Posiciona uma imagem em cada extremidade (esquerda e direita) da faixa de 20cm da caneca.

        Por padrão (quando path_2 está vazio), a imagem do Lado 1 é duplicada no Lado 2.
        O Lado 1 fica encostado na extremidade esquerda (x_offset) e o Lado 2 na extremidade direita
        (x_offset + mug_width), mantendo todo o espaço restante no centro em branco.
        """
        left_path = data.get("path", "")
        right_path = data.get("path_2", "") or left_path

        half_w = self.mug_width // 2
        max_side_w = half_w - self.dual_side_gap
        max_side_h = self.mug_height

        if left_path and os.path.exists(left_path):
            left_img = ImageOps.contain(
                self._open_rgb(left_path),
                (max_side_w, max_side_h),
                method=Image.Resampling.LANCZOS,
            )
            lx = x_offset
            ly = y_offset + (self.mug_height - left_img.height) // 2
            a4_image.paste(left_img, (lx, ly))

        if right_path and os.path.exists(right_path):
            right_img = ImageOps.contain(
                self._open_rgb(right_path),
                (max_side_w, max_side_h),
                method=Image.Resampling.LANCZOS,
            )
            rx = x_offset + self.mug_width - right_img.width
            ry = y_offset + (self.mug_height - right_img.height) // 2
            a4_image.paste(right_img, (rx, ry))

    def process_and_assemble(self, images_data, icc_profile_path):
        """Monta as artes no A4 e aplica o perfil ICC se disponível. Retorna a imagem A4 final."""
        a4_image = Image.new("RGB", (self.a4_width, self.a4_height), "white")
        
        spacing = (self.a4_height - (3 * self.mug_height)) // 4
        y_offsets = [
            spacing,
            spacing + self.mug_height + spacing,
            spacing + 2 * self.mug_height + 2 * spacing
        ]
        
        x_offset = (self.a4_width - self.mug_width) // 2
        
        for i, data in enumerate(images_data):
            mode = data["mode"]
            if mode == "Dois Lados":
                self._paste_dual_sides(a4_image, data, x_offset, y_offsets[i])
                continue

            img_path = data["path"]
            if img_path and os.path.exists(img_path):
                img = self._open_rgb(img_path)
                if mode == "Cortar":
                    # Corta pelo centro preservando a proporção
                    processed_img = ImageOps.fit(img, (self.mug_width, self.mug_height), 
                                                 method=Image.Resampling.LANCZOS, centering=(0.5, 0.5))
                elif mode == "Centralizar":
                    # Ajusta à altura correta mantendo a proporção original
                    new_width = max(1, round(img.width * self.mug_height / img.height))
                    processed_img = img.resize((new_width, self.mug_height), Image.Resampling.LANCZOS)
                    
                    # Se ficar mais larga que a folha, corta o excesso pelo centro
                    if new_width > self.a4_width:
                        left = (new_width - self.a4_width) // 2
                        processed_img = processed_img.crop((left, 0, left + self.a4_width, self.mug_height))
                        new_width = self.a4_width
                    
                    # Centraliza horizontalmente na folha
                    a4_image.paste(processed_img, ((self.a4_width - new_width) // 2, y_offsets[i]))
                    continue
                else:
                    # Estica para forçar o tamanho exato
                    processed_img = img.resize((self.mug_width, self.mug_height), Image.Resampling.LANCZOS)
                
                a4_image.paste(processed_img, (x_offset, y_offsets[i]))

        # Aplica o Perfil ICC antes da prévia
        if icc_profile_path and os.path.exists(icc_profile_path):
            srgb_profile = ImageCms.createProfile("sRGB")
            try:
                target_profile = ImageCms.getOpenProfile(icc_profile_path)
                a4_final = ImageCms.profileToProfile(
                    a4_image,
                    srgb_profile,
                    target_profile,
                    renderingIntent=0,
                    outputMode='RGB'
                )
                return a4_final
            except Exception as icc_err:
                raise Exception(f"Não foi possível aplicar o perfil ICC.\n{str(icc_err)}")
        return a4_image

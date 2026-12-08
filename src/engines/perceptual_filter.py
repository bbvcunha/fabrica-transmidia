"""Pré-Filtro Perceptual Local `DINOv2 / CLIP` (`M5`) a US$ 0 antes do VLM pago.

- Extrai 4–6 frames espaçados por clipe via `ffmpeg` (sem `shell=True`).
- Calcula similaridade de cosseno contra ativos canônicos (`D-15`/`D-16`):
  - Backends reais `DINOv2` e `CLIP` via extra opcional `[vision]` (`torch` + `transformers`);
  - Fallback determinístico leve baseado em `OpenCV` + `NumPy` (histograma espacial HSV +
    gradiente Sobel) ou `Pillow` puro para testes offline rápidos.
- Estritamente proibido usar `ArcFace` em personagens 3D estilizados (AGENTS.md Seção 3).
"""

from __future__ import annotations

import importlib
import math
import subprocess
from collections.abc import Sequence
from pathlib import Path
from typing import Any, Literal, Protocol

from PIL import Image
from pydantic import BaseModel, ConfigDict, Field

from src.engines.media_inspector import probe_media_duration_sec


class FrameSimilarityScore(BaseModel):
    """Score de similaridade de cosseno de um frame amostrado contra o melhor ativo canônico."""

    model_config = ConfigDict(extra="forbid")

    frame_path: str = Field(min_length=1)
    best_reference_path: str = Field(min_length=1)
    cosine_similarity: float = Field(ge=-1.0, le=1.0)


class PerceptualFilterResult(BaseModel):
    """Resultado do pré-filtro local `M5` para descarte precoce antes de gastar VLM."""

    model_config = ConfigDict(extra="forbid")

    passed: bool
    rejected_early: bool
    backend_used: str = Field(min_length=1)
    threshold: float = Field(ge=0.0, le=1.0)
    mean_similarity: float = Field(ge=-1.0, le=1.0)
    min_similarity: float = Field(ge=-1.0, le=1.0)
    max_similarity: float = Field(ge=-1.0, le=1.0)
    frame_scores: list[FrameSimilarityScore] = Field(default_factory=list)
    extracted_frame_paths: list[str] = Field(default_factory=list)
    reason: str | None = None


class EmbeddingBackend(Protocol):
    """Interface comum para extratores de embedding perceptual (DINOv2, CLIP ou leve local)."""

    @property
    def backend_name(self) -> str: ...

    def embed_image(self, image_path: Path) -> list[float]: ...


def l2_normalize(vector: Sequence[float]) -> list[float]:
    """Normaliza vetor para norma L2 unitária."""
    norm = math.sqrt(sum(v * v for v in vector))
    if norm <= 1e-12:
        return [0.0 for _ in vector]
    return [float(v / norm) for v in vector]


def cosine_similarity(vec_a: Sequence[float], vec_b: Sequence[float]) -> float:
    """Calcula similaridade de cosseno determinística no intervalo `[-1.0, 1.0]`."""
    if len(vec_a) != len(vec_b) or not vec_a:
        raise ValueError(
            f"Vetores incompatíveis para similaridade de cosseno: {len(vec_a)} vs {len(vec_b)}."
        )
    dot = sum(a * b for a, b in zip(vec_a, vec_b, strict=True))
    norm_a = math.sqrt(sum(a * a for a in vec_a))
    norm_b = math.sqrt(sum(b * b for b in vec_b))
    if norm_a <= 1e-12 or norm_b <= 1e-12:
        return 0.0
    sim = dot / (norm_a * norm_b)
    return round(max(-1.0, min(1.0, sim)), 6)


def extract_clip_frames(
    clip_path: Path,
    output_dir: Path,
    *,
    num_frames: int = 5,
) -> list[Path]:
    """Extrai `4–6` frames espaçados uniformemente de um clipe `.mp4` via `ffmpeg`."""
    if not clip_path.is_file():
        raise FileNotFoundError(f"Clipe não encontrado para extração de frames: {clip_path}")
    if not (4 <= num_frames <= 6):
        raise ValueError(f"num_frames deve estar entre 4 e 6 (recebido {num_frames}).")

    output_dir.mkdir(parents=True, exist_ok=True)
    duration = probe_media_duration_sec(clip_path)

    from src.engines.concurrency import acquire_heavy_job_slot, get_ffmpeg_timeout_sec

    # Amostra entre 10% e 90% da duração para capturar ação central e cauda
    extracted: list[Path] = []
    with acquire_heavy_job_slot("ffmpeg_extract_frames"):
        for idx in range(num_frames):
            ratio = 0.10 + (0.80 * idx / float(max(1, num_frames - 1)))
            ts = min(max(0.0, duration * ratio), max(0.0, duration - 0.04))
            frame_out = output_dir / f"{clip_path.stem}_frame_{idx + 1:02d}.png"
            cmd = [
                "ffmpeg",
                "-y",
                "-ss",
                f"{ts:.3f}",
                "-i",
                str(clip_path),
                "-frames:v",
                "1",
                str(frame_out),
            ]
            proc = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                check=False,
                timeout=get_ffmpeg_timeout_sec(),
            )
            if proc.returncode != 0 or not frame_out.is_file():
                raise RuntimeError(
                    f"Falha ao extrair frame {idx + 1} de {clip_path}: {proc.stderr[-400:]}"
                )
            extracted.append(frame_out)
    return extracted


class LightweightPerceptualBackend:
    """Fallback determinístico offline (HSV + Sobel via OpenCV/NumPy ou Pillow puro)."""

    @property
    def backend_name(self) -> str:
        try:
            importlib.import_module("cv2")
            importlib.import_module("numpy")
            return "opencv_hsv_sobel_fallback"
        except ImportError:
            return "pillow_spatial_rgb_fallback"

    def embed_image(self, image_path: Path) -> list[float]:
        """Extrai descritor visual normalizado (cor + estrutura espacial + gradiente)."""
        if not image_path.is_file():
            raise FileNotFoundError(f"Imagem não encontrada para embedding: {image_path}")

        try:
            cv2: Any = importlib.import_module("cv2")
            np: Any = importlib.import_module("numpy")
            return self._embed_opencv(image_path, cv2=cv2, np=np)
        except ImportError:
            return self._embed_pillow(image_path)

    @staticmethod
    def _embed_opencv(image_path: Path, *, cv2: Any, np: Any) -> list[float]:
        img = cv2.imread(str(image_path))
        if img is None:
            raise ValueError(f"OpenCV não conseguiu decodificar a imagem: {image_path}")
        resized = cv2.resize(img, (128, 128), interpolation=cv2.INTER_AREA)
        hsv = cv2.cvtColor(resized, cv2.COLOR_BGR2HSV)

        # Histograma HSV global (16 H + 8 S + 8 V = 32 dims)
        hist_h = cv2.calcHist([hsv], [0], None, [16], [0, 180]).flatten()
        hist_s = cv2.calcHist([hsv], [1], None, [8], [0, 256]).flatten()
        hist_v = cv2.calcHist([hsv], [2], None, [8], [0, 256]).flatten()
        hsv_vec = np.concatenate([hist_h, hist_s, hist_v]).astype("float64")
        hsv_sum = float(hsv_vec.sum()) or 1.0
        hsv_vec = hsv_vec / hsv_sum

        # Grade espacial RGB 4x4 (48 dims) para detectar troca de layout/enquadramento
        grid = cv2.resize(resized, (4, 4), interpolation=cv2.INTER_AREA).astype("float64") / 255.0
        spatial_vec = grid.flatten() * 0.6

        # Histograma de orientação de gradiente Sobel (8 bins)
        gray = cv2.cvtColor(resized, cv2.COLOR_BGR2GRAY)
        gx = cv2.Sobel(gray, cv2.CV_64F, 1, 0, ksize=3)
        gy = cv2.Sobel(gray, cv2.CV_64F, 0, 1, ksize=3)
        mag = np.sqrt(gx * gx + gy * gy)
        ang = (np.arctan2(gy, gx) + math.pi) / (2.0 * math.pi)
        bins = np.clip((ang * 8).astype("int64"), 0, 7)
        grad_hist = np.bincount(
            bins.flatten(),
            weights=mag.flatten(),
            minlength=8,
        ).astype("float64")
        grad_sum = float(grad_hist.sum()) or 1.0
        grad_vec = (grad_hist / grad_sum) * 0.4

        combined = np.concatenate([hsv_vec, spatial_vec, grad_vec]).tolist()
        return l2_normalize([float(x) for x in combined])

    @staticmethod
    def _embed_pillow(image_path: Path) -> list[float]:
        with Image.open(image_path) as raw_img:
            rgb = raw_img.convert("RGB")
            small = rgb.resize((64, 64))
            hist = small.histogram()
            # Compacta histograma RGB (768 -> 48 bins)
            hist_48: list[float] = []
            for start in range(0, 768, 16):
                hist_48.append(float(sum(hist[start : start + 16])))
            total_h = sum(hist_48) or 1.0
            hist_norm = [v / total_h for v in hist_48]

            grid = rgb.resize((4, 4))
            spatial = [byte / 255.0 * 0.6 for byte in grid.tobytes()]
            return l2_normalize(hist_norm + spatial)


class TransformersVisionBackend:
    """Backend `DINOv2` ou `CLIP` real sobre `torch` + `transformers` (extra `[vision]`)."""

    DEFAULT_MODELS: dict[str, str] = {
        "dinov2": "facebook/dinov2-small",
        "clip": "openai/clip-vit-base-patch32",
    }

    def __init__(
        self,
        *,
        family: Literal["dinov2", "clip"] = "dinov2",
        model_id: str | None = None,
        device: str = "cpu",
    ) -> None:
        self.family = family
        self.model_id = model_id or self.DEFAULT_MODELS[family]
        self.device = device
        self._torch: Any = None
        self._processor: Any = None
        self._model: Any = None

    @property
    def backend_name(self) -> str:
        return f"{self.family}:{self.model_id}"

    def _ensure_loaded(self) -> None:
        if self._model is not None:
            return
        try:
            torch_mod = importlib.import_module("torch")
            transformers_mod = importlib.import_module("transformers")
        except ImportError as exc:
            raise ImportError(
                "Dependências opcionais de visão ('torch', 'transformers') não instaladas. "
                "Instale com: uv sync --extra vision"
            ) from exc

        self._torch = torch_mod
        if self.family == "clip":
            self._processor = transformers_mod.CLIPProcessor.from_pretrained(self.model_id)
            self._model = transformers_mod.CLIPModel.from_pretrained(self.model_id).to(self.device)
        else:
            self._processor = transformers_mod.AutoImageProcessor.from_pretrained(self.model_id)
            self._model = transformers_mod.AutoModel.from_pretrained(self.model_id).to(self.device)
        self._model.eval()

    def embed_image(self, image_path: Path) -> list[float]:
        """Extrai embedding L2-normalizado com `DINOv2` (CLS token) ou `CLIP` (image features)."""
        from src.engines.concurrency import acquire_heavy_job_slot

        with acquire_heavy_job_slot(f"vision_{self.family}"):
            self._ensure_loaded()
            with Image.open(image_path) as img:
                rgb = img.convert("RGB")
                inputs = self._processor(images=rgb, return_tensors="pt").to(self.device)
                with self._torch.no_grad():
                    if self.family == "clip":
                        feats = self._model.get_image_features(**inputs)
                    else:
                        outputs = self._model(**inputs)
                        feats = outputs.last_hidden_state[:, 0, :]
                vec = feats[0].detach().cpu().tolist()
        return l2_normalize([float(x) for x in vec])


class LocalPerceptualFilter:
    """Pré-filtro local `M5` (DINOv2/CLIP com fallback leve determinístico) antes do VLM."""

    def __init__(
        self,
        *,
        backend: EmbeddingBackend | None = None,
        prefer_vision_model: Literal["dinov2", "clip", "lightweight"] = "lightweight",
        threshold: float = 0.55,
        min_frame_threshold: float = 0.40,
        num_frames: int = 5,
    ) -> None:
        self._backend = backend
        self.prefer_vision_model = prefer_vision_model
        self.threshold = threshold
        self.min_frame_threshold = min_frame_threshold
        self.num_frames = num_frames

    def _resolve_backend(self) -> EmbeddingBackend:
        if self._backend is not None:
            return self._backend
        if self.prefer_vision_model in {"dinov2", "clip"}:
            try:
                candidate = TransformersVisionBackend(family=self.prefer_vision_model)
                candidate._ensure_loaded()
                self._backend = candidate
                return candidate
            except Exception:
                self._backend = LightweightPerceptualBackend()
                return self._backend
        self._backend = LightweightPerceptualBackend()
        return self._backend

    def evaluate_images(
        self,
        frame_paths: Sequence[Path],
        reference_paths: Sequence[Path],
        *,
        threshold: float | None = None,
        min_frame_threshold: float | None = None,
    ) -> PerceptualFilterResult:
        """Avalia similaridade de cosseno entre frames extraídos e referências canônicas."""
        valid_frames = [p for p in frame_paths if p.is_file()]
        valid_refs = [p for p in reference_paths if p.is_file()]
        eff_threshold = self.threshold if threshold is None else threshold
        eff_min_threshold = (
            self.min_frame_threshold if min_frame_threshold is None else min_frame_threshold
        )

        backend = self._resolve_backend()
        if not valid_frames:
            raise ValueError("Nenhum frame válido informado para o pré-filtro perceptual.")
        if not valid_refs:
            return PerceptualFilterResult(
                passed=True,
                rejected_early=False,
                backend_used=backend.backend_name,
                threshold=eff_threshold,
                mean_similarity=1.0,
                min_similarity=1.0,
                max_similarity=1.0,
                frame_scores=[],
                extracted_frame_paths=[str(p) for p in valid_frames],
                reason="Sem imagens de referência em disco; prosseguindo para VLM.",
            )

        ref_embeddings = [(ref, backend.embed_image(ref)) for ref in valid_refs]
        scores: list[FrameSimilarityScore] = []
        for frame in valid_frames:
            frame_vec = backend.embed_image(frame)
            best_ref_path = str(ref_embeddings[0][0])
            best_sim = -1.0
            for ref_path, ref_vec in ref_embeddings:
                sim = cosine_similarity(frame_vec, ref_vec)
                if sim > best_sim:
                    best_sim = sim
                    best_ref_path = str(ref_path)
            scores.append(
                FrameSimilarityScore(
                    frame_path=str(frame),
                    best_reference_path=best_ref_path,
                    cosine_similarity=best_sim,
                )
            )

        sims = [s.cosine_similarity for s in scores]
        mean_sim = round(sum(sims) / float(len(sims)), 6)
        min_sim = round(min(sims), 6)
        max_sim = round(max(sims), 6)

        passed = mean_sim >= eff_threshold and min_sim >= eff_min_threshold
        reason: str | None = None
        if not passed:
            reason = (
                f"Descarte precoce perceptual ({backend.backend_name}): "
                f"mean={mean_sim:.3f} (min={min_sim:.3f}) abaixo dos limiares "
                f"mean>={eff_threshold:.2f} / min>={eff_min_threshold:.2f}."
            )

        return PerceptualFilterResult(
            passed=passed,
            rejected_early=not passed,
            backend_used=backend.backend_name,
            threshold=eff_threshold,
            mean_similarity=mean_sim,
            min_similarity=min_sim,
            max_similarity=max_sim,
            frame_scores=scores,
            extracted_frame_paths=[str(p) for p in valid_frames],
            reason=reason,
        )

    def evaluate_clip(
        self,
        clip_path: Path,
        reference_paths: Sequence[Path],
        *,
        work_dir: Path,
        num_frames: int | None = None,
        threshold: float | None = None,
        min_frame_threshold: float | None = None,
    ) -> PerceptualFilterResult:
        """Extrai 4–6 frames do clipe via FFmpeg e executa pré-filtro perceptual local."""
        frames = extract_clip_frames(
            clip_path,
            work_dir,
            num_frames=num_frames if num_frames is not None else self.num_frames,
        )
        return self.evaluate_images(
            frames,
            reference_paths,
            threshold=threshold,
            min_frame_threshold=min_frame_threshold,
        )

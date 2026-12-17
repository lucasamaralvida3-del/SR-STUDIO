//! Ponte entre o SR Studio e os algoritmos de foto do PhotoCraft (MIT ou Apache-2.0).
//!
//! Só funções em C simples: a foto chega como RGBA de 8 bits e as máscaras como um byte por ponto
//! (0 a 255). Toda função devolve um número: 1 deu certo, 0 não achou nada, negativo é erro. Nenhuma
//! falha daqui atravessa para o Python: um `panic` vira -2.

use std::panic::{AssertUnwindSafe, catch_unwind};
use std::slice;

use photocraft_algo::matting::{RefineParams, refine_buffer};
use photocraft_algo::remove::remove_with;
use photocraft_algo::segment::{self, RgbImage, Sampler, grabcut, quick, subject};
use photocraft_geom::Rect;
use photocraft_raster::Interrupt;

const BAD: i32 = -1;
const PANIC: i32 = -2;
const CANCELLED: i32 = -3;
const MAX_POINTS: usize = 1 << 26;

/// Chamada de volta: recebe o andamento de 0 a 1 e devolve 0 para parar.
type Progress = Option<extern "C" fn(f32) -> i32>;

fn guarded(work: impl FnOnce() -> i32) -> i32 {
    catch_unwind(AssertUnwindSafe(work)).unwrap_or(PANIC)
}

fn area(w: u32, h: u32) -> Option<usize> {
    let n = (w as usize).checked_mul(h as usize)?;
    (w > 0 && h > 0 && n <= MAX_POINTS).then_some(n)
}

/// A foto para a seleção: RGBA direto, com o transparente fazendo borda.
struct Photo<'a> {
    w: i32,
    h: i32,
    px: &'a [u8],
}

impl Sampler for Photo<'_> {
    fn rgba(&self, r: Rect) -> Vec<[f32; 4]> {
        let mut out = Vec::with_capacity(r.width() as usize * r.height() as usize);
        for y in r.y0..r.y1 {
            for x in r.x0..r.x1 {
                out.push(if x < 0 || y < 0 || x >= self.w || y >= self.h {
                    [0.0; 4]
                } else {
                    let i = (y as usize * self.w as usize + x as usize) * 4;
                    [0, 1, 2, 3].map(|c| f32::from(self.px[i + c]) / 255.0)
                });
            }
        }
        out
    }
}

fn canvas(w: u32, h: u32) -> Rect {
    Rect::new(0, 0, w as i32, h as i32)
}

fn write_region(found: Option<segment::Region>, w: u32, h: u32, out: &mut [u8]) -> i32 {
    out.fill(0);
    let Some(region) = found else { return 0 };
    let b = region.bbox.intersect(&canvas(w, h));
    let wide = region.bbox.width() as usize;
    for y in b.y0..b.y1 {
        for x in b.x0..b.x1 {
            let from = (y - region.bbox.y0) as usize * wide + (x - region.bbox.x0) as usize;
            out[y as usize * w as usize + x as usize] = region.mask[from];
        }
    }
    i32::from(out.iter().any(|v| *v > 0))
}

/// Versão da ponte, para o Python conferir que carregou a certa.
#[unsafe(no_mangle)]
pub extern "C" fn sr_foto_version() -> i32 {
    104
}

/// Apaga o que está marcado em `hole` e completa com o que há em volta. `rgba` é alterado no lugar.
///
/// # Safety
/// `rgba` tem `w*h*4` bytes e `hole` tem `w*h`.
#[unsafe(no_mangle)]
pub unsafe extern "C" fn sr_foto_remove(w: u32, h: u32, rgba: *mut u8, hole: *const u8, seed: u64, progress: Progress) -> i32 {
    guarded(|| {
        let Some(n) = area(w, h) else { return BAD };
        if rgba.is_null() || hole.is_null() {
            return BAD;
        }
        let (px, marks) = unsafe { (slice::from_raw_parts_mut(rgba, n * 4), slice::from_raw_parts(hole, n)) };
        let hole: Vec<bool> = marks.iter().map(|v| *v > 127).collect();
        if !hole.iter().any(|m| *m) {
            return 0;
        }
        // Cor multiplicada pela transparência: a cor escondida de um ponto invisível não vaza para o remendo.
        let img: Vec<f32> = px
            .chunks_exact(4)
            .flat_map(|p| {
                let a = f32::from(p[3]) / 255.0;
                [f32::from(p[0]) / 255.0 * a, f32::from(p[1]) / 255.0 * a, f32::from(p[2]) / 255.0 * a, a]
            })
            .collect();
        let stop = std::sync::atomic::AtomicBool::new(false);
        let cancel = || stop.load(std::sync::atomic::Ordering::Relaxed);
        let tell = |share: f32| {
            if let Some(call) = progress {
                if call(share) == 0 {
                    stop.store(true, std::sync::atomic::Ordering::Relaxed);
                }
            }
        };
        let Ok(done) = remove_with(w as usize, h as usize, 4, &img, &hole, seed, &Interrupt::new(&cancel, &tell)) else { return CANCELLED };
        for (i, p) in px.chunks_exact_mut(4).enumerate().filter(|(i, _)| hole[*i]) {
            let a = done[i * 4 + 3].clamp(0.0, 1.0);
            for c in 0..3 {
                let v = if a > 0.002 { done[i * 4 + c] / a } else { 0.0 };
                p[c] = (v.clamp(0.0, 1.0) * 255.0).round() as u8;
            }
            p[3] = (a * 255.0).round() as u8;
        }
        1
    })
}

/// Pincel de seleção: `points` são pares x,y por onde o mouse passou; `size` é o diâmetro.
///
/// # Safety
/// `rgba` tem `w*h*4` bytes, `points` tem `count*2` números e `out` tem `w*h` bytes.
#[unsafe(no_mangle)]
pub unsafe extern "C" fn sr_foto_brush(w: u32, h: u32, rgba: *const u8, points: *const f32, count: u32, size: f32, out: *mut u8) -> i32 {
    guarded(|| {
        let Some(n) = area(w, h) else { return BAD };
        if rgba.is_null() || points.is_null() || out.is_null() || count == 0 || !(size > 0.0) {
            return BAD;
        }
        let (px, flat, out) = unsafe { (slice::from_raw_parts(rgba, n * 4), slice::from_raw_parts(points, count as usize * 2), slice::from_raw_parts_mut(out, n)) };
        let path: Vec<(f32, f32)> = flat.chunks_exact(2).map(|p| (p[0], p[1])).collect();
        let photo = Photo { w: w as i32, h: h as i32, px };
        write_region(quick::quick_select(&quick::CutSampler(&photo), canvas(w, h), &path, size), w, h, out)
    })
}

/// O objeto dentro de um retângulo.
///
/// # Safety
/// `rgba` tem `w*h*4` bytes e `out` tem `w*h`.
#[unsafe(no_mangle)]
pub unsafe extern "C" fn sr_foto_object(w: u32, h: u32, rgba: *const u8, x0: i32, y0: i32, x1: i32, y1: i32, out: *mut u8) -> i32 {
    guarded(|| {
        let Some(n) = area(w, h) else { return BAD };
        if rgba.is_null() || out.is_null() {
            return BAD;
        }
        let (px, out) = unsafe { (slice::from_raw_parts(rgba, n * 4), slice::from_raw_parts_mut(out, n)) };
        let photo = Photo { w: w as i32, h: h as i32, px };
        write_region(grabcut::object_select(&photo, canvas(w, h), Rect::new(x0, y0, x1, y1), 160_000), w, h, out)
    })
}

/// O produto principal da foto, sem a pessoa marcar nada.
///
/// # Safety
/// `rgba` tem `w*h*4` bytes e `out` tem `w*h`.
#[unsafe(no_mangle)]
pub unsafe extern "C" fn sr_foto_subject(w: u32, h: u32, rgba: *const u8, out: *mut u8) -> i32 {
    guarded(|| {
        let Some(n) = area(w, h) else { return BAD };
        if rgba.is_null() || out.is_null() {
            return BAD;
        }
        let (px, out) = unsafe { (slice::from_raw_parts(rgba, n * 4), slice::from_raw_parts_mut(out, n)) };
        let photo = Photo { w: w as i32, h: h as i32, px };
        write_region(subject::select_subject(&photo, canvas(w, h)), w, h, out)
    })
}

/// Ajusta a borda de uma máscara ao desenho da foto. `shift` de -100 (menor) a 100 (maior).
///
/// # Safety
/// `rgba` tem `w*h*4` bytes e `mask` tem `w*h`.
#[unsafe(no_mangle)]
pub unsafe extern "C" fn sr_foto_refine(w: u32, h: u32, rgba: *const u8, mask: *mut u8, radius: f32, smooth: f32, feather: f32, shift: f32) -> i32 {
    guarded(|| {
        let Some(n) = area(w, h) else { return BAD };
        if rgba.is_null() || mask.is_null() {
            return BAD;
        }
        let (px, mask) = unsafe { (slice::from_raw_parts(rgba, n * 4), slice::from_raw_parts_mut(mask, n)) };
        let (wide, tall) = (w as usize, h as usize);
        let image = RgbImage::from_fn(wide, tall, |x, y| {
            let i = (y * wide + x) * 4;
            let a = f32::from(px[i + 3]) / 255.0;
            [0, 1, 2].map(|c| f32::from(px[i + c]) / 255.0 * a + 0.5 * (1.0 - a))
        });
        let plain: Vec<f32> = mask.iter().map(|v| f32::from(*v) / 255.0).collect();
        let wish = RefineParams { radius, smart_radius: true, smooth, feather, contrast: 0.0, shift_edge: shift };
        for (to, from) in mask.iter_mut().zip(refine_buffer(Some(&image), &plain, wide, tall, &wish)) {
            *to = (from.clamp(0.0, 1.0) * 255.0).round() as u8;
        }
        1
    })
}

#[cfg(test)]
mod tests {
    use super::*;

    /// Fundo cinza com textura e um quadrado vermelho no meio.
    fn scene(w: usize, h: usize) -> Vec<u8> {
        (0..w * h)
            .flat_map(|i| {
                let (x, y) = (i % w, i / w);
                if (w / 3..2 * w / 3).contains(&x) && (h / 3..2 * h / 3).contains(&y) { [210, 30, 40, 255] } else { [150 + ((x * 7 + y * 3) % 9) as u8, 150, 155, 255] }
            })
            .collect()
    }

    #[test]
    fn removes_the_marked_object() {
        let (w, h) = (150u32, 120u32);
        let mut px = scene(150, 120);
        let hole: Vec<u8> = px.chunks_exact(4).map(|p| if p[0] > 200 { 255 } else { 0 }).collect();
        let (w0, h0) = (w as usize, h as usize);
        let hole: Vec<u8> = (0..w0 * h0).map(|i| if (46..104).contains(&(i % w0)) && (36..84).contains(&(i / w0)) { 255 } else { hole[i] }).collect();
        assert_eq!(unsafe { sr_foto_remove(w, h, px.as_mut_ptr(), hole.as_ptr(), 1, None) }, 1);
        assert!(px.chunks_exact(4).all(|p| p[0] < 175 && p[3] == 255));
    }

    #[test]
    fn finds_the_object_by_brush_box_and_alone() {
        let (w, h) = (150u32, 120u32);
        let px = scene(150, 120);
        let inside = |mask: &[u8]| {
            let hit = mask.iter().zip(px.chunks_exact(4)).filter(|(m, p)| (**m > 127) == (p[0] > 200)).count();
            hit as f32 / mask.len() as f32
        };
        let mut mask = vec![0u8; 150 * 120];
        let points = [70.0f32, 60.0, 80.0, 60.0];
        assert_eq!(unsafe { sr_foto_brush(w, h, px.as_ptr(), points.as_ptr(), 2, 14.0, mask.as_mut_ptr()) }, 1);
        assert!(inside(&mask) > 0.97);
        assert_eq!(unsafe { sr_foto_object(w, h, px.as_ptr(), 40, 30, 110, 90, mask.as_mut_ptr()) }, 1);
        assert!(inside(&mask) > 0.97);
        assert_eq!(unsafe { sr_foto_subject(w, h, px.as_ptr(), mask.as_mut_ptr()) }, 1);
        assert!(inside(&mask) > 0.95);
        assert_eq!(unsafe { sr_foto_refine(w, h, px.as_ptr(), mask.as_mut_ptr(), 3.0, 0.0, 0.0, 0.0) }, 1);
        assert!(inside(&mask) > 0.95);
    }

    #[test]
    fn bad_input_is_refused() {
        assert_eq!(unsafe { sr_foto_subject(0, 10, std::ptr::null(), std::ptr::null_mut()) }, BAD);
        assert_eq!(unsafe { sr_foto_remove(4, 4, std::ptr::null_mut(), std::ptr::null(), 1, None) }, BAD);
    }
}

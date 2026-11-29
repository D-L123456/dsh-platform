import * as THREE from 'three'

const W = 256, H = 128

function makeCanvas(w = W, h = H): { canvas: HTMLCanvasElement; ctx: CanvasRenderingContext2D } {
  const canvas = document.createElement('canvas')
  canvas.width = w; canvas.height = h
  const ctx = canvas.getContext('2d')!
  return { canvas, ctx }
}

function toTexture(canvas: HTMLCanvasElement): THREE.CanvasTexture {
  const tex = new THREE.CanvasTexture(canvas)
  tex.wrapS = THREE.RepeatWrapping
  tex.wrapT = THREE.ClampToEdgeWrapping
  tex.colorSpace = THREE.SRGBColorSpace
  return tex
}

function hash(x: number, y: number, seed: number): number {
  let h = (x | 0) * 374761393 + (y | 0) * 668265263 + seed * 1013904223
  h = (h ^ (h >> 13)) * 1274126177
  h = h ^ (h >> 16)
  return ((h & 0x7fffffff) / 0x7fffffff)
}

function smoothstep(t: number): number { return t * t * (3 - 2 * t) }
function lerp(a: number, b: number, t: number): number { return a + (b - a) * t }
function clamp(v: number, lo: number, hi: number): number { return Math.max(lo, Math.min(hi, v)) }

function valueNoise(x: number, y: number, seed: number): number {
  const ix = Math.floor(x), iy = Math.floor(y)
  const fx = x - ix, fy = y - iy
  const a = hash(ix, iy, seed)
  const b = hash(ix + 1, iy, seed)
  const c = hash(ix, iy + 1, seed)
  const d = hash(ix + 1, iy + 1, seed)
  const u = smoothstep(fx), v = smoothstep(fy)
  return lerp(lerp(a, b, u), lerp(c, d, u), v)
}

function fbm(x: number, y: number, octaves: number, seed: number, persistence = 0.5, lacunarity = 2): number {
  let sum = 0, amp = 1, freq = 1, max = 0
  for (let i = 0; i < octaves; i++) {
    sum += amp * valueNoise(x * freq, y * freq, seed + i * 100)
    max += amp
    amp *= persistence
    freq *= lacunarity
  }
  return sum / max
}

function ridgedFbm(x: number, y: number, octaves: number, seed: number): number {
  let sum = 0, amp = 1, freq = 1, max = 0
  for (let i = 0; i < octaves; i++) {
    const n = 1 - Math.abs(2 * valueNoise(x * freq, y * freq, seed + i * 100) - 1)
    sum += amp * n * n
    max += amp
    amp *= 0.5
    freq *= 2
  }
  return sum / max
}

type ColorFn = (u: number, v: number) => [number, number, number]

function generateCanvas(colorFn: ColorFn, w = W, h = H): HTMLCanvasElement {
  const { canvas, ctx } = makeCanvas(w, h)
  const img = ctx.createImageData(w, h)
  for (let y = 0; y < h; y++) {
    for (let x = 0; x < w; x++) {
      const u = x / w, v = y / h
      const [r, g, b] = colorFn(u, v)
      const i = (y * w + x) * 4
      img.data[i] = clamp(r, 0, 255)
      img.data[i + 1] = clamp(g, 0, 255)
      img.data[i + 2] = clamp(b, 0, 255)
      img.data[i + 3] = 255
    }
  }
  ctx.putImageData(img, 0, 0)
  return canvas
}

function generateNormalMap(heightCanvas: HTMLCanvasElement, strength = 3): HTMLCanvasElement {
  const w = heightCanvas.width, h = heightCanvas.height
  const hCtx = heightCanvas.getContext('2d')!
  const hData = hCtx.getImageData(0, 0, w, h).data
  const { canvas, ctx } = makeCanvas(w, h)
  const nData = ctx.createImageData(w, h)
  for (let y = 0; y < h; y++) {
    for (let x = 0; x < w; x++) {
      const x1 = (x + 1) % w, x2 = (x - 1 + w) % w
      const y1 = (y + 1) % h, y2 = (y - 1 + h) % h
      const hL = hData[(y * w + x2) * 4]
      const hR = hData[(y * w + x1) * 4]
      const hD = hData[(y2 * w + x) * 4]
      const hU = hData[(y1 * w + x) * 4]
      const dx = (hR - hL) / 255 * strength
      const dy = (hU - hD) / 255 * strength
      const nx = -dx, ny = -dy, nz = 1
      const len = Math.sqrt(nx * nx + ny * ny + nz * nz)
      const i = (y * w + x) * 4
      nData.data[i] = (nx / len * 0.5 + 0.5) * 255
      nData.data[i + 1] = (ny / len * 0.5 + 0.5) * 255
      nData.data[i + 2] = (nz / len * 0.5 + 0.5) * 255
      nData.data[i + 3] = 255
    }
  }
  ctx.putImageData(nData, 0, 0)
  return canvas
}

function cloneCanvas(src: HTMLCanvasElement): HTMLCanvasElement {
  const c = document.createElement('canvas')
  c.width = src.width; c.height = src.height
  c.getContext('2d')!.drawImage(src, 0, 0)
  return c
}

function addCloudsToCanvas(src: HTMLCanvasElement, seed: number): HTMLCanvasElement {
  const c = cloneCanvas(src)
  const ctx = c.getContext('2d')!
  const w = c.width, h = c.height
  const img = ctx.getImageData(0, 0, w, h)
  for (let y = 0; y < h; y++) {
    for (let x = 0; x < w; x++) {
      const u = x / w, v = y / h
      const cloud = fbm(u * 6, v * 3, 5, seed, 0.55)
      const threshold = 0.55
      if (cloud > threshold) {
        const a = clamp((cloud - threshold) / (1 - threshold) * 200, 0, 200)
        const i = (y * w + x) * 4
        img.data[i] = lerp(img.data[i], 240, a / 255)
        img.data[i + 1] = lerp(img.data[i + 1], 245, a / 255)
        img.data[i + 2] = lerp(img.data[i + 2], 255, a / 255)
      }
    }
  }
  ctx.putImageData(img, 0, 0)
  return c
}

function addCityLightsToCanvas(src: HTMLCanvasElement, seed: number): HTMLCanvasElement {
  const c = cloneCanvas(src)
  const ctx = c.getContext('2d')!
  const w = c.width, h = c.height
  const img = ctx.getImageData(0, 0, w, h)
  for (let y = 0; y < h; y++) {
    for (let x = 0; x < w; x++) {
      const u = x / w, v = y / h
      const city = ridgedFbm(u * 20, v * 10, 3, seed)
      if (city > 0.6) {
        const intensity = (city - 0.6) / 0.4
        const i = (y * w + x) * 4
        img.data[i] = clamp(img.data[i] + intensity * 120, 0, 255)
        img.data[i + 1] = clamp(img.data[i + 1] + intensity * 90, 0, 255)
        img.data[i + 2] = clamp(img.data[i + 2] + intensity * 30, 0, 255)
      }
    }
  }
  ctx.putImageData(img, 0, 0)
  return c
}

function addAuroraToCanvas(src: HTMLCanvasElement, color: [number, number, number], seed: number): HTMLCanvasElement {
  const c = cloneCanvas(src)
  const ctx = c.getContext('2d')!
  const w = c.width, h = c.height
  const img = ctx.getImageData(0, 0, w, h)
  for (let y = 0; y < h; y++) {
    for (let x = 0; x < w; x++) {
      const u = x / w, v = y / h
      const band = Math.sin(v * Math.PI * 3 + fbm(u * 4, v * 2, 3, seed) * 4)
      if (band > 0.5) {
        const a = (band - 0.5) / 0.5 * 0.4
        const i = (y * w + x) * 4
        img.data[i] = clamp(img.data[i] + a * color[0], 0, 255)
        img.data[i + 1] = clamp(img.data[i + 1] + a * color[1], 0, 255)
        img.data[i + 2] = clamp(img.data[i + 2] + a * color[2], 0, 255)
      }
    }
  }
  ctx.putImageData(img, 0, 0)
  return c
}

function mix(a: [number, number, number], b: [number, number, number], t: number): [number, number, number] {
  return [lerp(a[0], b[0], t), lerp(a[1], b[1], t), lerp(a[2], b[2], t)]
}

const PLANET_COLORS: Record<string, [number, number, number]> = {
  rock: [120, 100, 80],
  ice: [80, 140, 200],
  gasStripe: [40, 180, 200],
  gasSwirl: [140, 100, 200],
  greenRock: [80, 160, 100],
  mars: [180, 80, 50],
  jupiter: [220, 160, 80],
  neptune: [60, 100, 180],
}

const PLANET_COLOR_FNS: Record<string, ColorFn> = {
  rock: (u, v) => {
    const e = fbm(u * 8, v * 4, 6, 1)
    const r = ridgedFbm(u * 16, v * 8, 4, 2)
    if (e < 0.42) return mix([30, 25, 20], [60, 50, 40], e / 0.42)
    return mix([100, 85, 65], [150, 130, 100], r)
  },
  ice: (u, v) => {
    const e = fbm(u * 7, v * 3.5, 6, 3)
    const polar = Math.abs(v - 0.5) * 2
    if (e < 0.45) return mix([20, 50, 100], [40, 90, 150], e / 0.45)
    if (polar > 0.7) return [220, 235, 255]
    return mix([100, 150, 200], [180, 220, 240], e)
  },
  gasStripe: (u, v) => {
    const band = Math.sin(v * Math.PI * 8 + fbm(u * 4, v * 8, 4, 4) * 2)
    const turb = fbm(u * 6, v * 12, 5, 5)
    return mix([20, 120, 140], [60, 200, 220], band * 0.5 + 0.5 + turb * 0.2)
  },
  gasSwirl: (u, v) => {
    const swirl = fbm(u * 5, v * 3, 5, 6)
    const band = Math.sin(v * Math.PI * 6 + swirl * 3)
    const spot = Math.exp(-((u - 0.3) ** 2 + (v - 0.6) ** 2) * 30)
    let c: [number, number, number] = mix([80, 50, 140], [140, 100, 200], band * 0.5 + 0.5)
    c = mix(c, [200, 80, 60], spot * 0.6)
    return c
  },
  greenRock: (u, v) => {
    const e = fbm(u * 8, v * 4, 6, 7)
    const r = ridgedFbm(u * 14, v * 7, 4, 8)
    if (e < 0.4) return mix([20, 50, 80], [30, 80, 120], e / 0.4)
    if (e < 0.55) return mix([60, 120, 60], [80, 160, 80], (e - 0.4) / 0.15)
    return mix([100, 140, 70], [140, 120, 60], r)
  },
  mars: (u, v) => {
    const e = fbm(u * 9, v * 4.5, 6, 9)
    const r = ridgedFbm(u * 18, v * 9, 4, 10)
    const polar = Math.abs(v - 0.5) * 2
    if (polar > 0.82) return [230, 220, 210]
    if (e < 0.4) return mix([80, 30, 15], [120, 50, 25], e / 0.4)
    return mix([160, 70, 35], [200, 110, 60], r)
  },
  jupiter: (u, v) => {
    const band = Math.sin(v * Math.PI * 12 + fbm(u * 3, v * 10, 4, 11) * 3)
    const turb = fbm(u * 8, v * 16, 5, 12)
    const spot = Math.exp(-((u - 0.35) ** 2 + (v - 0.62) ** 2) * 25)
    let c: [number, number, number] = mix([160, 100, 40], [230, 180, 100], band * 0.5 + 0.5)
    c = mix(c, [200, 60, 30], spot * 0.7)
    c = mix(c, [255, 220, 160], turb * 0.15)
    return c
  },
  neptune: (u, v) => {
    const band = Math.sin(v * Math.PI * 8 + fbm(u * 4, v * 8, 4, 13) * 2)
    const swirl = fbm(u * 6, v * 4, 5, 14)
    const spot = Math.exp(-((u - 0.5) ** 2 + (v - 0.5) ** 2) * 20)
    let c: [number, number, number] = mix([30, 60, 130], [60, 100, 180], band * 0.5 + 0.5)
    c = mix(c, [10, 30, 80], spot * 0.4)
    c = mix(c, [100, 140, 200], swirl * 0.2)
    return c
  },
}

const REAL_TEXTURE_MAP: Record<string, string> = {
  rock: '2k_moon.jpg',
  ice: '2k_venus_surface.jpg',
  gasStripe: '2k_neptune.jpg',
  gasSwirl: '2k_jupiter.jpg',
  greenRock: '2k_earth_daymap.jpg',
  mars: '2k_mars.jpg',
  jupiter: '2k_saturn.jpg',
  neptune: '2k_uranus.jpg',
}

const texLoader = new THREE.TextureLoader()

function loadRealTexture(filename: string): THREE.Texture {
  const tex = texLoader.load(
    `/textures/planets/${filename}`,
    (t) => { t.needsUpdate = true },
    undefined,
    (e) => console.error(`[texture] FAILED to load: ${filename}`, e)
  )
  tex.wrapS = THREE.RepeatWrapping
  tex.wrapT = THREE.ClampToEdgeWrapping
  tex.colorSpace = THREE.SRGBColorSpace
  tex.anisotropy = 4
  return tex
}

export function getPlanetTexture(textureType: string): THREE.Texture {
  const fn = PLANET_COLOR_FNS[textureType] || PLANET_COLOR_FNS.rock
  return toTexture(generateCanvas(fn))
}

export function getPlanetNormalMap(textureType: string): THREE.Texture {
  const fn = PLANET_COLOR_FNS[textureType] || PLANET_COLOR_FNS.rock
  const heightCanvas = generateCanvas(fn)
  const normalCanvas = generateNormalMap(heightCanvas, 3)
  const tex = new THREE.CanvasTexture(normalCanvas)
  tex.wrapS = THREE.RepeatWrapping
  tex.wrapT = THREE.ClampToEdgeWrapping
  return tex
}

export function sunTexture(): THREE.Texture {
  return loadRealTexture('2k_sun.jpg')
}

export function moonTexture(): THREE.Texture {
  return loadRealTexture('2k_moon.jpg')
}

export function earthCloudsTexture(): THREE.Texture {
  return loadRealTexture('2k_earth_clouds.jpg')
}

export function earthNightTexture(): THREE.Texture {
  return loadRealTexture('2k_earth_nightmap.jpg')
}

export function saturnRingTexture(): THREE.Texture {
  return loadRealTexture('2k_saturn_ring_alpha.png')
}

export function glowTexture(): THREE.Texture {
  const canvas = document.createElement('canvas')
  canvas.width = canvas.height = 128
  const ctx = canvas.getContext('2d')!
  const grad = ctx.createRadialGradient(64, 64, 0, 64, 64, 64)
  grad.addColorStop(0, 'rgba(255,255,255,1)')
  grad.addColorStop(0.3, 'rgba(255,255,255,0.4)')
  grad.addColorStop(1, 'rgba(255,255,255,0)')
  ctx.fillStyle = grad
  ctx.fillRect(0, 0, 128, 128)
  return new THREE.CanvasTexture(canvas)
}

export interface PlanetTextureSet {
  levels: THREE.Texture[]
  normalMap: THREE.Texture | null
  clouds: THREE.Texture | null
  nightLights: THREE.Texture | null
}

export function makePlanetTextureLevels(textureType: string, color: string): PlanetTextureSet {
  const filename = REAL_TEXTURE_MAP[textureType] || '2k_moon.jpg'
  const baseTex = loadRealTexture(filename)

  const isEarth = textureType === 'greenRock'
  const clouds = isEarth ? earthCloudsTexture() : null
  const nightLights = isEarth ? earthNightTexture() : null

  let normalMap: THREE.Texture | null = null
  if (isEarth) {
    normalMap = texLoader.load('/textures/planets/earth_normal.jpg')
    normalMap.wrapS = THREE.RepeatWrapping
    normalMap.wrapT = THREE.ClampToEdgeWrapping
  }

  return {
    levels: [baseTex, baseTex, baseTex, baseTex],
    normalMap,
    clouds,
    nightLights,
  }
}

export function makeGlow(tex: THREE.Texture, color: number, size: number, opacity = 0.5): THREE.Sprite {
  const sprite = new THREE.Sprite(new THREE.SpriteMaterial({
    map: tex, color, transparent: true, opacity, depthWrite: false, blending: THREE.AdditiveBlending,
  }))
  sprite.scale.set(size, size, 1)
  return sprite
}

export function makeOrbitLine(radius: number, color: number, opacity: number, segments = 128): THREE.Line {
  const pts: THREE.Vector3[] = []
  for (let i = 0; i <= segments; i++) {
    const a = (i / segments) * Math.PI * 2
    pts.push(new THREE.Vector3(Math.cos(a) * radius, 0, Math.sin(a) * radius))
  }
  const geo = new THREE.BufferGeometry().setFromPoints(pts)
  const mat = new THREE.LineBasicMaterial({ color, transparent: true, opacity, depthWrite: false })
  return new THREE.Line(geo, mat)
}

export function makeRing(innerR: number, outerR: number, color: number, opacity: number): THREE.Mesh {
  const geo = new THREE.RingGeometry(innerR, outerR, 64)
  const mat = new THREE.MeshBasicMaterial({
    color, transparent: true, opacity, side: THREE.DoubleSide, depthWrite: false, blending: THREE.AdditiveBlending,
  })
  const ring = new THREE.Mesh(geo, mat)
  ring.rotation.x = Math.PI / 2
  return ring
}

export function makeTexturedRing(innerR: number, outerR: number, texture: THREE.Texture, opacity: number): THREE.Mesh {
  const geo = new THREE.RingGeometry(innerR, outerR, 128, 1)
  const pos = geo.attributes.position as THREE.BufferAttribute
  const uv = geo.attributes.uv as THREE.BufferAttribute
  for (let i = 0; i < pos.count; i++) {
    const x = pos.getX(i), y = pos.getY(i)
    const r = Math.sqrt(x * x + y * y)
    const t = (r - innerR) / Math.max(outerR - innerR, 1e-6)
    const angle = Math.atan2(y, x)
    uv.setXY(i, (angle / (Math.PI * 2) + 0.5), t)
  }
  uv.needsUpdate = true
  const mat = new THREE.MeshBasicMaterial({
    map: texture, transparent: true, opacity, side: THREE.DoubleSide, depthWrite: false, alphaTest: 0.01,
  })
  const ring = new THREE.Mesh(geo, mat)
  ring.rotation.x = Math.PI / 2
  return ring
}

export function makeCloudSphere(radius: number, texture: THREE.Texture, opacity: number): THREE.Mesh {
  const geo = new THREE.SphereGeometry(radius, 32, 32)
  const mat = new THREE.MeshStandardMaterial({
    map: texture, transparent: true, opacity, depthWrite: false,
    blending: THREE.NormalBlending, roughness: 1, metalness: 0,
  })
  return new THREE.Mesh(geo, mat)
}

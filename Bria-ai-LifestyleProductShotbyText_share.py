import os
import time
import base64
import requests
from io import BytesIO
from PIL import Image

# Configuration
SOURCE_IMAGE_PATH = "YOUR_IMAGE_PATH.png"
OUTPUT_DIR = "catalog_outputs"
BRIA_API_TOKEN = os.getenv("BRIA_API_TOKEN", "YOUR_API_TOKEN")
BRIA_ENDPOINT = "https://engine.prod.bria-api.com/v1/product/lifestyle_shot_by_text"

# Placement positions and names
PLACEMENTS = ["left_center", "bottom_center", "upper_center"]
PLACEMENT_NAMES = ["left", "bottom", "upper"]
SHOT_SIZE = [1000, 1000]
NUM_RESULTS_PER_PLACEMENT = 1  # how many variations to request per placement


# Scene descriptions (~90–110 words each)
ENVIRONMENTS = [
    {
        "name": "country_kitchen",
        "description": (
            "A bird’s‑eye view of a cosy country kitchen table at mid‑morning; from above, the embroidered tissue with its delicate back‑stitch lemon design is neatly folded on a rustic wooden surface beside a bowl of freshly picked lemons and a sprig of rosemary. Open shelves filled with ceramic dishes and preserves are visible at the edge of the frame, warm sunlight streams in, casting gentle shadows and highlighting the artisanal detail of the lemon motif."
        ),
    },
    {
        "name": "french_courtyard",
        "description": (
            "Looking straight down onto an intimate French courtyard patio at golden hour; the embroidered tissue, showcasing its bright lemon motif, rests on a wrought‑iron bistro table; terracotta pots with lemon trees, encircle the table, their leaves and tiny fruits arranged harmoniously from above; a vintage teapot and teacup add charm, while fairy lights and climbing vines create soft patterns on the ground; the overhead view emphasizes the composition and craftsmanship of the back‑stitch embroidery."
        ),
    },
    {
        "name": "minimalist_studio",
        "description": (
            "A top‑down still life in a minimalist studio setup with a neutral backdrop; the embroidered tissue is displayed flat on a clean beige surface, its lemon design and precise stitching sharply in focus; a single fresh lemon and a sprig of mint lie nearby to complement the motif; soft diffused lighting from above produces subtle shadows that enhance the texture without distraction; the uncluttered bird’s‑eye composition draws the viewer’s eye directly to the hand‑crafted lemon embroidery."
        ),
    },
]


# 1. Call Bria API once per environment for all placements (SYNC MODE ONLY)
def call_bria(image_b64, scene_description, placements=PLACEMENTS, timeout=120):
    payload = {
        "file": image_b64,
        "scene_description": scene_description,
        "placement_type": "manual_placement",
        "manual_placement_selection": placements, 
        "shot_size": SHOT_SIZE,
        "num_results": NUM_RESULTS_PER_PLACEMENT,
        "optimize_description": True,
        "mode": "high_control",
        "sync": True,  # SYNC MODE - API waits and returns results directly
    }
    headers = {"Content-Type": "application/json", "api_token": BRIA_API_TOKEN}
    try:
        print(f"Calling Bria API (sync mode) for {len(PLACEMENTS)} placements...")
        resp = requests.post(BRIA_ENDPOINT, json=payload, headers=headers, timeout=timeout)
        resp.raise_for_status()
        data = resp.json()
        # Flat list of URLs (len(placements) * num_results)
        urls = [item[0] for item in data.get("result", [])]
        print(f"API response received with {len(urls)} URLs")
        return urls
    except Exception as e:
        print(f"API error: {str(e)[:70]}")
        return []

# 2.  Download image using requests with api_token header
def download_image(url):
    try:
        headers = {"api_token": BRIA_API_TOKEN}
        print(f"Downloading images from CloudFront")
        resp = requests.get(url, headers=headers, timeout=30) # timeout of 30 seconds to avoid timeouts
        resp.raise_for_status()
        img = Image.open(BytesIO(resp.content)).convert("RGB") # Returns a PIL.Image object. Converts the image to RGB mode.
        print(f"Image downloaded")
        return img
    except Exception as e:
        print(f"Download failed: {str(e)[:60]}") # print the error message if not 200
        return None

# 3. Create a grid from a list of PIL Images
def assemble_grid(images, cols):
    if not images:
        return None
    rows = (len(images) + cols - 1) // cols
    w, h = images[0].size
    grid = Image.new("RGB", (cols * w, rows * h), "white")
    for idx, img in enumerate(images):
        r, c = divmod(idx, cols)
        grid.paste(img, (c * w, r * h))
    return grid

# 4. Main function to generate the catalog (fully synchronous)
def main():
    os.makedirs(OUTPUT_DIR, exist_ok=True)
    # Read and base64‑encode your source image once
    with open(SOURCE_IMAGE_PATH, "rb") as f:
        image_b64 = base64.b64encode(f.read()).decode("utf-8")

    all_images = []
    # Loop over each environment and get 3 placement variations
    for env_idx, env in enumerate(ENVIRONMENTS, 1):
        print(f"\nProcessing environment {env_idx}/{len(ENVIRONMENTS)}: {env['name']}")
        urls = call_bria(image_b64, env["description"], placements=PLACEMENTS) or []


        # Download images synchronously, takes each URL and fetches it from Bria
        print(f"Downloading {len(urls)} images...")
        imgs = []
        for url in urls:
            img = download_image(url)
            if img:
                imgs.append(img)

        # Save images to environment-specific folder as PNG
        env_dir = os.path.join(OUTPUT_DIR, env["name"])
        os.makedirs(env_dir, exist_ok=True)

        if imgs:
            # If multiple results per placement, name like left_1.png, left_2.png, ...
            total_expected = len(PLACEMENTS) * NUM_RESULTS_PER_PLACEMENT
            if len(imgs) == total_expected and NUM_RESULTS_PER_PLACEMENT > 1:
                for p_idx, placement_name in enumerate(PLACEMENT_NAMES):
                    for r in range(NUM_RESULTS_PER_PLACEMENT):
                        idx = p_idx * NUM_RESULTS_PER_PLACEMENT + r
                        if idx < len(imgs):
                            filename = f"{placement_name}_{r+1}.png"
                            imgs[idx].save(os.path.join(env_dir, filename))
            else:
                # Fallback: one image per placement
                for img, name in zip(imgs, PLACEMENT_NAMES):
                    img.save(os.path.join(env_dir, f"{name}.png"))

        all_images.extend(imgs)
        print(f"Saved {len(imgs)} images for {env['name']}")

    # Build a 3×3 catalogue grid and save
    if all_images:
        print(f"\n Assembling catalog grid...")
        final_grid = assemble_grid(all_images, cols=len(PLACEMENTS))
        final_grid.save(os.path.join(OUTPUT_DIR, "complete_catalog.png"))
        print(f"Complete catalog grid saved to {OUTPUT_DIR}/complete_catalog.png")

if __name__ == "__main__":
    main()

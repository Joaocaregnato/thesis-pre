/**
 * GEE Script: Export pasture degradation and LULC data for Brazil (2022)
 * Reproduces data used in Bolfe et al. (2025) ISPRS Annals
 *
 * HOW TO USE:
 * 1. Go to https://code.earthengine.google.com/
 * 2. Paste this entire script
 * 3. Run - tasks will appear in the Tasks tab
 * 4. Download GeoTIFFs to Google Drive, then move to data/raw/pastagem/
 *
 * Assets used:
 *   - MapBiomas Collection 10 Pasture Vigor (degradation proxy)
 *   - MapBiomas Collection 9 LULC (land use 2022)
 */

// -----------------------------------------------------------------------
// 0. STUDY AREA
// -----------------------------------------------------------------------
var brazil = ee.FeatureCollection("projects/google/maps/feature-collections/brazil/brazil")
              .first().geometry();

// Alternatively use IBGE boundaries:
// var brazil = ee.FeatureCollection("users/YOUR_USER/BR_UF_2022").geometry().convexHull();


// -----------------------------------------------------------------------
// 1. PASTURE VIGOR / DEGRADATION (MapBiomas Collection 10)
//    3 classes: 1 = high vigor (not degraded), 2 = medium (moderate), 3 = low (severe)
//    Paper uses: EVI >= 0.6 (absent), 0.4-0.6 (intermediate), <= 0.4 (severe)
// -----------------------------------------------------------------------
var pastureVigor = ee.Image(
  "projects/mapbiomas-public/assets/brazil/lulc/collection10/" +
  "mapbiomas_brazil_collection10_pasture_vigor_v3"
);

// Select year 2022 (band named 'pasture_vigor_2022')
var vigor2022 = pastureVigor.select("pasture_vigor_2022");

// Reclassify to paper's 3-class scheme:
//   1 = Absent (not degraded)  → keep as 1
//   2 = Intermediate (moderate) → keep as 2
//   3 = Severe                  → keep as 3
var degradation2022 = vigor2022.remap([1, 2, 3], [1, 2, 3])
  .rename("degradation_2022")
  .toByte();

print("Pasture vigor 2022 - unique values:", degradation2022.reduceRegion({
  reducer: ee.Reducer.frequencyHistogram(),
  geometry: brazil,
  scale: 250,
  maxPixels: 1e12
}));

// Export pasture degradation raster
Export.image.toDrive({
  image: degradation2022,
  description: "pasture_degradation_2022_250m",
  folder: "bolfe2025_repro",
  fileNamePrefix: "pasture_degradation_2022",
  region: brazil,
  scale: 250,
  crs: "EPSG:4674",  // SIRGAS 2000
  maxPixels: 1e12,
  fileFormat: "GeoTIFF"
});


// -----------------------------------------------------------------------
// 2. LAND USE / LAND COVER 2022 (MapBiomas Collection 9)
//    Used to identify existing croplands and exclude from analysis
//    Class 39 = Soybean, 20 = Sugar Cane, 41 = Other temporary crops
//    Class 15 = Pasture
// -----------------------------------------------------------------------
var lulc = ee.Image(
  "projects/mapbiomas-public/assets/brazil/lulc/collection9/" +
  "mapbiomas_brazil_collection9_integration_v3"
);

var lulc2022 = lulc.select("classification_2022");

// Pasture mask (class 15)
var pastureMask = lulc2022.eq(15).rename("pasture_mask");

// Existing cropland mask (classes 39, 20, 41, 46, 47, 48)
var cropMask = lulc2022.eq(39)
  .or(lulc2022.eq(20))
  .or(lulc2022.eq(41))
  .or(lulc2022.eq(46))
  .or(lulc2022.eq(47))
  .or(lulc2022.eq(48))
  .rename("crop_mask");

var lulcExport = pastureMask.addBands(cropMask).addBands(lulc2022.rename("lulc_2022"));

Export.image.toDrive({
  image: lulcExport,
  description: "mapbiomas_lulc_pasture_crop_2022_30m",
  folder: "bolfe2025_repro",
  fileNamePrefix: "mapbiomas_lulc_pasture_crop_2022",
  region: brazil,
  scale: 30,
  crs: "EPSG:4674",
  maxPixels: 1e13,
  fileFormat: "GeoTIFF"
});


// -----------------------------------------------------------------------
// 3. AREA CALCULATION BY BIOME (validation table)
//    Reproduces Table 1 from paper
// -----------------------------------------------------------------------
var biomes = ee.FeatureCollection(
  "projects/mapbiomas-public/assets/brazil/biomes/collection9/mapbiomas_brazil_biomes_v1"
);

// Area of degraded pasture (moderate + severe) per biome
var degradedMask = degradation2022.gte(2);  // classes 2 and 3 = degraded

var areaByBiome = degradedMask.multiply(ee.Image.pixelArea()).divide(1e4)  // hectares
  .reduceRegions({
    collection: biomes,
    reducer: ee.Reducer.sum().setOutputs(["area_ha"]),
    scale: 250,
    crs: "EPSG:4674"
  });

print("Degraded pasture area (ha) by biome:", areaByBiome);

Export.table.toDrive({
  collection: areaByBiome,
  description: "degraded_pasture_area_by_biome_2022",
  folder: "bolfe2025_repro",
  fileNamePrefix: "degraded_pasture_by_biome",
  fileFormat: "CSV"
});


// -----------------------------------------------------------------------
// 4. VISUALIZATION
// -----------------------------------------------------------------------
Map.centerObject(brazil, 4);

Map.addLayer(
  degradation2022,
  {
    min: 1, max: 3,
    palette: ["#2ecc71", "#f39c12", "#e74c3c"],  // green, orange, red
  },
  "Degradação de Pastagem 2022 (1=ausente, 2=moderada, 3=severa)"
);

Map.addLayer(
  lulc2022,
  { min: 1, max: 62, palette: require("users/mapbiomas/modules:Palettes.js").get("classification9") },
  "MapBiomas LULC 2022",
  false
);

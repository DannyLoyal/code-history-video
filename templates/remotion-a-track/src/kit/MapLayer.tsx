import React from 'react';
import {geoArea, geoGraticule10, geoMercator, geoPath} from 'd3-geo';
import type {FeatureCollection, Geometry, Position} from 'geojson';
import {theme} from '../theme';

export interface MapCamera {lon: number; lat: number; zoom: number}
export const EARTH_RADIUS_KM = 6371.0088;
export const BASE_SCALE = 410;

// Deliberately schematic coastlines: no modern political borders or external files.
export const DEMO_LAND: FeatureCollection = {
  type: 'FeatureCollection',
  features: [
    {type: 'Feature', properties: {name: '示意西岸'}, geometry: {type: 'Polygon', coordinates: [
      [[90, 65], [145, 62], [160, 50], [148, 42], [142, 32], [122, 20], [108, 8], [98, 20], [90, 65]],
    ]}},
    {type: 'Feature', properties: {name: '示意东岸'}, geometry: {type: 'Polygon', coordinates: [
      [[-165, 65], [-115, 65], [-100, 46], [-116, 30], [-105, 15], [-120, 20], [-136, 43], [-158, 55], [-165, 65]],
    ]}},
    {type: 'Feature', properties: {name: '示意岛屿'}, geometry: {type: 'MultiPolygon', coordinates: [
      [[[137, 36], [144, 44], [146, 41], [140, 33], [137, 36]]],
      [[[-160, 23], [-154, 20], [-157, 18], [-162, 21], [-160, 23]]],
    ]}},
  ],
};

// D3's spherical polygon convention differs from RFC 7946. Normalize each
// MultiPolygon member separately; reversing all its rings preserves holes.
const normalizePolygon = (coordinates: Position[][]): Position[][] => {
  const rings = coordinates.map(ring => ring.map(position => [...position]));
  return geoArea({type: 'Polygon', coordinates: rings}) > 2 * Math.PI
    ? rings.map(ring => ring.reverse()) : rings;
};
const normalizeGeometry = (geometry: Geometry): Geometry => {
  if (geometry.type === 'Polygon') return {...geometry, coordinates: normalizePolygon(geometry.coordinates)};
  if (geometry.type === 'MultiPolygon') return {...geometry, coordinates: geometry.coordinates.map(normalizePolygon)};
  if (geometry.type === 'GeometryCollection') return {...geometry, geometries: geometry.geometries.map(normalizeGeometry)};
  return geometry;
};
export const fixPolygonWinding = (land: FeatureCollection): FeatureCollection => ({
  ...land, features: land.features.map(feature => ({...feature, geometry: feature.geometry && normalizeGeometry(feature.geometry)})),
});

export const createProjection = (camera: MapCamera) => geoMercator()
  .rotate([-camera.lon, 0]).center([0, camera.lat])
  .scale(BASE_SCALE * camera.zoom)
  .translate([theme.canvas.width / 2, theme.canvas.height * 0.53])
  .clipExtent([[0, 0], [theme.canvas.width, theme.canvas.height]]);

// Mercator local horizontal scale at camera latitude. It is not a fixed decorative bar.
export const mapScaleBar = (camera: MapCamera, maxPx = 190) => {
  const pixelsPerKm = BASE_SCALE * camera.zoom / (EARTH_RADIUS_KM * Math.cos(camera.lat * Math.PI / 180));
  const limitKm = maxPx / pixelsPerKm;
  const decade = 10 ** Math.floor(Math.log10(limitKm));
  const km = [1, 2, 5, 10].map(n => n * decade).filter(n => n <= limitKm).pop() ?? decade;
  return {km, px: km * pixelsPerKm};
};

const GRATICULE = geoGraticule10();

export const MapLayer: React.FC<{
  camera: MapCamera; progress: number; pulse: number;
  land?: FeatureCollection; clipId?: string;
}> = ({camera, progress, pulse, land = DEMO_LAND, clipId = 'land-clip'}) => {
  const normalizedLand = React.useMemo(() => fixPolygonWinding(land), [land]);
  const projection = createProjection(camera);
  const path = geoPath(projection);
  const coast = path(normalizedLand) ?? '';
  const route = path({type: 'LineString', coordinates: [[140, 34], [155, 38], [172, 40], [-171, 39], [-150, 37], [-130, 36]]}) ?? '';
  const tip = projection([140 + 90 * progress, 36 + Math.sin(progress * Math.PI) * 4]);
  return (
    <svg width={1920} height={1080} viewBox="0 0 1920 1080" style={{position: 'absolute', inset: 0}}>
      <defs>
        <clipPath id={clipId}><path d={coast}/></clipPath>
        <filter id={`${clipId}-glow`} x="-30%" y="-30%" width="160%" height="160%">
          <feGaussianBlur stdDeviation="5"/>
        </filter>
      </defs>
      <rect width={1920} height={1080} fill={theme.colors.ocean}/>
      <path d={path(GRATICULE) ?? ''} fill="none" stroke={theme.colors.coastline} opacity={0.3} strokeWidth={0.8}/>
      <path d={coast} fill={theme.colors.landBase}/>
      <g clipPath={`url(#${clipId})`}>
        <rect x={0} y={310} width={1920 * progress} height={450} fill={theme.colors.primaryFaction} opacity={0.16 + pulse * 0.08}/>
        <path d={route} fill="none" stroke={theme.colors.primaryFaction} strokeWidth={34} opacity={0.22}/>
      </g>
      <path d={coast} fill="none" stroke={theme.colors.coastline} strokeWidth={1.2}/>
      <path d={route} pathLength={1} strokeDasharray={`${Math.max(0.0001, progress)} 1`} fill="none" stroke={theme.colors.primaryFaction} strokeWidth={12} opacity={0.65} filter={`url(#${clipId}-glow)`}/>
      <path d={route} pathLength={1} strokeDasharray={`${Math.max(0.0001, progress)} 1`} fill="none" stroke={theme.colors.primaryFaction} strokeWidth={3.5}/>
      {tip && <circle cx={tip[0]} cy={tip[1]} r={7 + pulse * 7} fill={theme.colors.textPrimary} opacity={0.8}/>}
    </svg>
  );
};

from typing import Optional, Sequence

import pandas as pd
import geopandas as gpd
import numpy as np
from shapely.geometry import LineString
from shapelysmooth import chaikin_smooth
from shapelysmooth import taubin_smooth


def create_cross_sections(
    linestrings: gpd.GeoSeries,
    interval_distance: float,
    width: float,
    linestring_ids: Optional[Sequence] = None,
    smoothed: bool = False,
):
    """
    Create cross-sections at regular intervals along linestrings.

    Args:
        linestrings: Linestring geometries.
        interval_distance: Distance between cross-sections along the linestrings.
        width: Width of each cross-section.
        linestring_ids: Optional identifiers for each linestring. If None, the index of linestrings is used.
        smoothed: Whether to use smoothed angles for cross-sections.
    Returns:
        cross section linestrings
    """
    if linestring_ids is None:
        linestring_ids = linestrings.index
    else:
        if len(linestring_ids) != len(linestrings):
            raise ValueError("provided ids must match the length of linestrings")

    xsections = []
    for cid, linestring in zip(linestring_ids, linestrings):
        channel_xsections = _create_cross_sections(
            linestring, interval_distance, width, crs=linestrings.crs, smoothed=smoothed
        )
        # convert to DataFrame and add segment_id
        channel_xsections = gpd.GeoDataFrame(
            geometry=channel_xsections, crs=linestrings.crs
        )
        channel_xsections["linestring_id"] = cid
        xsections.append(channel_xsections)
    xsections = pd.concat(xsections)
    xsections["xs_id"] = np.arange(1, len(xsections) + 1)
    return xsections


def cross_sections_to_points(
    xs_linestrings: gpd.GeoDataFrame, point_interval: float
) -> gpd.GeoDataFrame:
    """Generate points along cross-section linestrings at regular intervals.

    Creates evenly-spaced points along each cross-section line, measuring distances
    from the center point. Points are labeled as 'center', 'positive', or 'negative'
    based on their position relative to the center point.


    Args:
        xs_linestrings: GeoDataFrame containing LineString geometries representing
            cross-sections. If 'xs_id' column is not present, sequential IDs will
            be automatically assigned.
        point_interval: Spacing between points along each cross-section, in the
            units of the GeoDataFrame's CRS.

    Returns:
        A GeoDataFrame with Point geometries containing columns:
            - xs_id: Cross-section identifier
            - side: Position relative to center ('center', 'positive', 'negative')
            - distance: Distance from center point (negative for upstream, positive
              for downstream)
            - geometry: Point geometry
            - Additional columns from input xs_linestrings are preserved
    """

    if "xs_id" not in xs_linestrings.columns:
        xs_linestrings["xs_id"] = np.arange(1, len(xs_linestrings) + 1)

    xs_points = []
    for xs_id, xs_linestring in xs_linestrings.groupby("xs_id"):
        for _, linestring in xs_linestring.iterrows():
            points = _points_along_linestring(
                linestring.geometry, point_interval, crs=xs_linestrings.crs
            )
            points["xs_id"] = xs_id
            # add other columns from xs_linestrings
            for col in xs_linestring.columns:
                if col != "geometry":
                    points[col] = linestring[col]
            xs_points.append(points)

    return gpd.GeoDataFrame(
        pd.concat(xs_points), crs=xs_linestrings.crs, geometry="geometry"
    ).reset_index(drop=True)


def _points_along_linestring(linestring, interval, crs=None):
    center = linestring.length / 2

    # Generate distances for all three directions
    pos_dists = np.arange(center + interval, linestring.length + interval, interval)
    neg_dists = np.arange(center - interval, -interval, -interval)

    distances = np.concatenate([[center], pos_dists, neg_dists])
    sides = ["center"] + ["positive"] * len(pos_dists) + ["negative"] * len(neg_dists)

    # Filter valid distances and create points
    valid_mask = (distances >= 0) & (distances <= linestring.length)
    points = [linestring.interpolate(d) for d in distances[valid_mask]]

    # relabel distances to be relative to the center
    distances = distances[valid_mask] - center

    return gpd.GeoDataFrame(
        {
            "side": [s for s, v in zip(sides, valid_mask) if v],
            "geometry": points,
            "distance": distances,
        },
        crs=crs,
    )


def _create_cross_sections(
    linestring, interval_distance, width, crs=None, smoothed=False
):
    # returns gpd.GeoSeries[gpd.LineString] for cross sections
    if smoothed:
        angles, points = _compute_perpendicular_angles_smoothed(
            linestring, interval_distance
        )
    else:
        angles, points = _compute_perpendicular_angles(linestring, interval_distance)

    lines = [
        _create_linestring(point, angle, width) for point, angle in zip(points, angles)
    ]
    series = gpd.GeoSeries(lines)
    if crs:
        series.crs = crs
    return series


def _points_on_either_side(linestring, distance, delta=1):
    left_delta = delta
    right_delta = delta

    if distance + delta > linestring.length:
        right_delta = linestring.length
    if distance - delta < 0:
        left_delta = 0

    left_point = linestring.interpolate(distance - left_delta)
    right_point = linestring.interpolate(distance + right_delta)
    return left_point, right_point


def _compute_perpendicular_angles(linestring, interval_distance):
    distances = np.arange(0, linestring.length + interval_distance, interval_distance)
    distances = distances[distances <= linestring.length]

    angles = []
    points = []
    for dist in distances:
        point = linestring.interpolate(dist)
        left_point, right_point = _points_on_either_side(linestring, dist)
        angle = np.arctan2(right_point.y - left_point.y, right_point.x - left_point.x)
        angle = angle + np.pi / 2  # rotate 90 degrees
        angles.append(angle)
        points.append(point)

    return angles, points


def _compute_perpendicular_angles_smoothed(linestring, interval_distance):
    """
    The smoothed approach calculates perpendicular angles from a smoothed
    version of the linestring (for more consistent, less jagged directions) but
    positions the actual cross-section lines on the original linestring (to
    maintain accurate spatial relationships).
    """
    smoothed_linestring = chaikin_smooth(taubin_smooth(linestring))
    angles, points = _compute_perpendicular_angles(
        smoothed_linestring, interval_distance
    )

    # pick a width that is sure to intersect with the original unsmoothed line
    new_points = []
    new_angles = []
    for point, angle in zip(points, angles):
        line = _create_linestring(point, angle, width=200)
        # get the closest intersection point on linestring to point
        intersection = linestring.intersection(line)

        # if intersection is a point, use it
        if intersection.geom_type == "Point":
            new_points.append(intersection)
            new_angles.append(angle)
        elif intersection.geom_type == "MultiPoint":
            points = list(intersection.geoms)
            distances = [point.distance(p) for p in points]
            closest_idx = np.argmin(distances)
            new_points.append(points[closest_idx])
            new_angles.append(angle)
        else:
            distance = linestring.project(point)
            new_point = linestring.interpolate(distance)
            new_points.append(new_point)
            new_angles.append(angle)

    return new_angles, new_points


def _create_linestring(point, angle, width):
    start_x = point.x - width / 2 * np.cos(angle)
    start_y = point.y - width / 2 * np.sin(angle)
    end_x = point.x + width / 2 * np.cos(angle)
    end_y = point.y + width / 2 * np.sin(angle)

    return LineString([(start_x, start_y), (end_x, end_y)])

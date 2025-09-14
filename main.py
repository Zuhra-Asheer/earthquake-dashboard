import pandas as pd
import geopandas as gpd
from shapely.geometry import Point
from bokeh.plotting import figure
from bokeh.models import (
    ColumnDataSource, GeoJSONDataSource, HoverTool, Slider, RangeSlider,
    Select, DateRangeSlider, Div
)
from bokeh.layouts import column, row
from bokeh.transform import linear_cmap
from bokeh.palettes import YlOrRd9
from bokeh.io import curdoc

pd.set_option('future.no_silent_downcasting', True)

# Load earthquake data
df = pd.read_csv("data/earthquake_data.csv")
df = df.dropna(subset=['latitude', 'longitude', 'time', 'mag'])
df['time'] = pd.to_datetime(df['time'])
df['size'] = df['mag'].apply(lambda x: max(5, x * 3))
df['risk_category'] = pd.cut(df['mag'], bins=[0, 2, 4, 6, 10],
                             labels=['Low', 'Medium', 'High', 'Very High'])

df['geometry'] = [Point(xy) for xy in zip(df.longitude, df.latitude)]
quake_gdf = gpd.GeoDataFrame(df, geometry='geometry', crs="EPSG:4326")

geo_df = gpd.read_file("data/sri_lanka_districts.geojson").to_crs(epsg=4326)
geo_df = geo_df.to_crs(epsg=3857)
quake_gdf = quake_gdf.to_crs(epsg=3857)

quake_gdf["x"] = quake_gdf.geometry.x
quake_gdf["y"] = quake_gdf.geometry.y

quake_source = ColumnDataSource(quake_gdf.drop(columns=["geometry"]))
geo_source = GeoJSONDataSource(geojson=geo_df.to_json())

p = figure(title="🌋 Earthquake Dashboard", x_axis_type="mercator", y_axis_type="mercator",
           width=1000, height=700, tools="pan,wheel_zoom,box_zoom,reset,save")
p.add_tile("CARTODBPOSITRON")

# Choropleth mapper (based on max_mag)
choropleth_mapper = linear_cmap(field_name='max_mag', palette=YlOrRd9, low=0, high=6)

patches = p.patches('xs', 'ys', source=geo_source,
                    fill_color=choropleth_mapper, fill_alpha=0.6,
                    line_color='white', line_width=0.5)

quake_renderer = p.scatter('x', 'y', size='size', source=quake_source,
                           color='red', alpha=0.8, line_color='black', line_width=1.5)

region_hover = HoverTool(renderers=[patches], tooltips=[
    ("District", "@shapeName"),
    ("Max Mag", "@max_mag"),
    ("Avg Mag", "@avg_mag"),
    ("Count", "@count"),
    ("Avg Depth", "@avg_depth")
])
quake_hover = HoverTool(renderers=[quake_renderer], tooltips=[
    ("Magnitude", "@mag"),
    ("Depth", "@depth"),
    ("Risk", "@risk_category"),
    ("Time", "@time{%Y-%m-%d %H:%M}"),
    ("Coordinates", "(@longitude{0.2f}, @latitude{0.2f})")
], formatters={'@time': 'datetime'})

p.add_tools(region_hover, quake_hover)

mag_slider = Slider(title="🔻 Minimum Magnitude", start=0.0, end=10.0, value=0.0, step=0.1)
depth_slider = RangeSlider(title="📏 Depth Range (km)", start=0, end=300, value=(0, 300), step=1)
date_slider = DateRangeSlider(title="📅 Time Range",
                              start=df['time'].min(), end=df['time'].max(),
                              value=(df['time'].min(), df['time'].max()))

risk_options = ["All"] + sorted(df['risk_category'].dropna().unique().tolist())
risk_select = Select(title="⚠️ Risk Category", value="All", options=risk_options)

info_div = Div(text=f"""
<h3>📊 Earthquake Dashboard</h3>
<p>Districts colored by <b>maximum recorded magnitude</b></p>
<p>Red dots show individual quakes</p>
""", width=320)

def update():
    min_mag = mag_slider.value
    min_depth, max_depth = depth_slider.value
    start_date, end_date = date_slider.value_as_datetime
    selected_risk = risk_select.value

    filtered = quake_gdf[
        (quake_gdf['mag'] >= min_mag) &
        (quake_gdf['depth'] >= min_depth) &
        (quake_gdf['depth'] <= max_depth) &
        (quake_gdf['time'] >= pd.to_datetime(start_date)) &
        (quake_gdf['time'] <= pd.to_datetime(end_date))
    ]
    if selected_risk != "All":
        filtered = filtered[filtered['risk_category'] == selected_risk]

    joined = gpd.sjoin(filtered, geo_df, how="inner", predicate="intersects")
    region_stats = joined.groupby("shapeName").agg({
        "mag": ["count", "mean", "max"],
        "depth": "mean"
    }).reset_index()
    region_stats.columns = ["district_name", "count", "avg_mag", "max_mag", "avg_depth"]

    updated_geo = geo_df.copy()
    updated_geo = updated_geo.merge(region_stats, left_on="shapeName", right_on="district_name", how="left").fillna(0).infer_objects(copy=False)

    geo_source.geojson = updated_geo.to_json()

    filtered["x"] = filtered.geometry.x
    filtered["y"] = filtered.geometry.y
    quake_source.data = filtered.drop(columns=["geometry"]).to_dict(orient="list")

for control in [mag_slider, depth_slider, date_slider, risk_select]:
    control.on_change('value', lambda attr, old, new: update())

controls = column(info_div, mag_slider, depth_slider, date_slider, risk_select, width=350)
layout = row(controls, p)
curdoc().add_root(layout)
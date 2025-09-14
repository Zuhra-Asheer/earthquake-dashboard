import pandas as pd
import geopandas as gpd
from shapely.geometry import Point
from bokeh.io import curdoc
from bokeh.models import (
    ColumnDataSource, HoverTool, Slider, RangeSlider, DateRangeSlider,
    Select, Div, CustomJS, ColorBar
)
from bokeh.plotting import figure
from bokeh.layouts import column, row
from bokeh.palettes import YlOrRd9, Viridis256
from bokeh.transform import log_cmap, linear_cmap
from bokeh.tile_providers import CARTODBPOSITRON

# Load earthquake data
df = pd.read_csv("data/earthquake_data.csv")
df = df.dropna(subset=['latitude', 'longitude', 'time', 'mag'])
df['time'] = pd.to_datetime(df['time'])
df['size'] = df['mag'].apply(lambda x: max(5, x * 3))
df['risk_category'] = pd.cut(df['mag'], bins=[0, 2, 4, 6, 10],
                             labels=['Low', 'Medium', 'High', 'Very High'])
df['risk_category'] = df['risk_category'].cat.add_categories('Unknown').fillna('Unknown').astype(str)

# Convert to GeoDataFrame
geometry = [Point(xy) for xy in zip(df.longitude, df.latitude)]
quake_gdf = gpd.GeoDataFrame(df, geometry=geometry, crs="EPSG:4326")

# Load geographic boundaries
try:
    geo_df = gpd.read_file("data/usa.geojson").to_crs(epsg=4326)
except:
    url = "https://raw.githubusercontent.com/datasets/geo-countries/master/data/countries.geojson"
    geo_df = gpd.read_file(url).to_crs(epsg=4326)

# Detect polygon name column
possible_name_cols = ['NAME', 'name', 'STATE_NAME', 'state', 'district', 'shapeName', 'admin1Name', 'ADMIN']
polygon_name_col = next((col for col in possible_name_cols if col in geo_df.columns), geo_df.columns[0])

# Spatial join and aggregation
joined = gpd.sjoin(quake_gdf, geo_df, how="inner", predicate="intersects")
region_stats = joined.groupby(polygon_name_col).agg({
    "mag": ["count", "mean", "max"],
    "depth": "mean"
}).reset_index()
region_stats.columns = [polygon_name_col, "count", "avg_mag", "max_mag", "avg_depth"]
geo_df = geo_df.merge(region_stats, on=polygon_name_col, how="left").fillna(0)

# Convert to Web Mercator
geo_df = geo_df.to_crs(epsg=3857)
quake_gdf = quake_gdf.to_crs(epsg=3857)
quake_gdf["x"] = quake_gdf.geometry.x
quake_gdf["y"] = quake_gdf.geometry.y

# Extract polygon coordinates for Bokeh patches
def extract_coordinates(geodf):
    xs, ys, names, counts, avg_mags, max_mags, avg_depths = [], [], [], [], [], [], []
    for _, row in geodf.iterrows():
        geom = row.geometry
        if geom.geom_type == 'Polygon':
            x, y = geom.exterior.xy
        elif geom.geom_type == 'MultiPolygon':
            x, y = geom.geoms[0].exterior.xy
        else:
            continue
        xs.append(list(x))
        ys.append(list(y))
        names.append(row[polygon_name_col])
        counts.append(row['count'])
        avg_mags.append(row['avg_mag'])
        max_mags.append(row['max_mag'])
        avg_depths.append(row['avg_depth'])
    return {
        'xs': xs, 'ys': ys, 'name': names,
        'count': counts, 'avg_mag': avg_mags,
        'max_mag': max_mags, 'avg_depth': avg_depths
    }

choropleth_data = extract_coordinates(geo_df)

# Debug prints (uncomment if needed)
# print("Count min:", min(choropleth_data['count']))
# print("Count max:", max(choropleth_data['count']))
# print(geo_df[['count']].describe())

geo_source = ColumnDataSource(choropleth_data)
quake_source = ColumnDataSource(quake_gdf.drop(columns=["geometry"]))

# Create figure
p = figure(
    title="🌋 Earthquake Dashboard",
    x_axis_type="mercator", y_axis_type="mercator",
    width=1000, height=700,
    tools="pan,wheel_zoom,box_zoom,reset,save",
    toolbar_location="above"
)
p.add_tile(CARTODBPOSITRON)

# Set map extent
x0, y0, x1, y1 = geo_df.total_bounds
p.x_range.start = x0 - 1e6
p.x_range.end = x1 + 1e6
p.y_range.start = y0 - 1e6
p.y_range.end = y1 + 1e6

# Use log color mapper for choropleth to handle skewed counts
# Avoid log(0) by setting low=1 and filtering zeros if needed
choropleth_mapper = log_cmap('count', palette=YlOrRd9, low=1, high=max(choropleth_data['count']))

patches = p.patches('xs', 'ys', source=geo_source, fill_color=choropleth_mapper,
                    fill_alpha=0.6, line_color='white', line_width=0.5)

color_bar_districts = ColorBar(color_mapper=choropleth_mapper['transform'], label_standoff=12, title='Earthquake Count')
p.add_layout(color_bar_districts, 'right')

# Earthquake points colored by magnitude
mag_min, mag_max = quake_gdf['mag'].min(), quake_gdf['mag'].max()
point_mapper = linear_cmap('mag', Viridis256, mag_min, mag_max)
quake_renderer = p.scatter('x', 'y', size='size', source=quake_source,
                           fill_color=point_mapper, line_color='black', alpha=0.8, line_width=1.5)

color_bar_points = ColorBar(color_mapper=point_mapper['transform'], label_standoff=12, title='Magnitude')
p.add_layout(color_bar_points, 'right')

# Hover tools
region_hover = HoverTool(renderers=[patches], tooltips=[
    ("Region", "@name"), ("Count", "@count"),
    ("Max Mag", "@max_mag{0.1f}"), ("Avg Mag", "@avg_mag{0.1f}"),
    ("Avg Depth", "@avg_depth{0.1f} km")
])
quake_hover = HoverTool(renderers=[quake_renderer], tooltips=[
    ("Magnitude", "@mag{0.1f}"), ("Depth", "@depth{0.1f} km"),
    ("Risk", "@risk_category"), ("Time", "@time{%Y-%m-%d %H:%M}"),
    ("Coordinates", "(@longitude{0.2f}, @latitude{0.2f})")
], formatters={'@time': 'datetime'})
p.add_tools(region_hover, quake_hover)

#Widgets
mag_slider = Slider(title="🔻 Minimum Magnitude", start=0.0, end=10.0, value=0.0, step=0.1, width=300)
depth_slider = RangeSlider(title="📏 Depth Range (km)", start=0, end=300, value=(0, 300), step=1, width=300)
date_slider = DateRangeSlider(title="📅 Time Range", start=df['time'].min(), end=df['time'].max(),
value=(df['time'].min(), df['time'].max()), width=300)
risk_options = ["All Risks"] + sorted(df['risk_category'].unique().tolist())
risk_select = Select(title="⚠️ Risk Category", value="All Risks", options=risk_options, width=300)

info_div = Div(text=f"""

<h3>📊 Earthquake Dashboard</h3> <p>Total earthquakes: {len(df):,}</p> <p>Regions colored by earthquake count</p> <p>Earthquake points colored by magnitude</p> <p>Basemap: CartoDB Positron</p> """, width=320, height=200)
#JavaScript callback
callback = CustomJS(args=dict(
source=quake_source,
original_data=quake_gdf.drop(columns=["geometry"]).to_dict(orient="list"),
title=p.title,
mag_slider=mag_slider,
depth_slider=depth_slider,
date_slider=date_slider,
risk_select=risk_select
), code="""
const min_mag = mag_slider.value;
const [min_depth, max_depth] = depth_slider.value;
const [start_date, end_date] = date_slider.value;
const selected_risk = risk_select.value;

const start_ts = new Date(start_date).getTime();
const end_ts = new Date(end_date).getTime();

const filtered_data = {};
for (const key in original_data) {
filtered_data[key] = [];
}

for (let i = 0; i < original_data.mag.length; i++) {
const quake_time = new Date(original_data.time[i]).getTime();
const in_time_range = quake_time >= start_ts && quake_time <= end_ts;
const in_mag_range = original_data.mag[i] >= min_mag;
const in_depth_range = original_data.depth[i] >= min_depth && original_data.depth[i] <= max_depth;
const correct_risk = selected_risk === "All Risks" || original_data.risk_category[i] === selected_risk;

if (in_time_range && in_mag_range && in_depth_range && correct_risk) {
    for (const key in filtered_data) {
        filtered_data[key].push(original_data[key][i]);
    }
}
}

source.data = filtered_data;
title.text = "🌋 Earthquake Dashboard – Showing " + filtered_data.mag.length + " of " + original_data.mag.length + " earthquakes";
source.change.emit();
""")

#Connect widgets
for control in [mag_slider, depth_slider, date_slider, risk_select]:
    control.js_on_change('value', callback)

#Layout
controls = column(info_div, mag_slider, depth_slider, date_slider, risk_select, width=350)
layout = row(controls, p)

curdoc().add_root(layout)
curdoc().title = "🌋 Earthquake Dashboard"

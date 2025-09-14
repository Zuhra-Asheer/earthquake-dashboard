from bokeh.plotting import figure, curdoc
from bokeh.models import ColumnDataSource, HoverTool, Slider, Select
from bokeh.layouts import column, row
import pandas as pd

print("🌍 Loading earthquake data...")

# Load the data
df = pd.read_csv('data/earthquake_data.csv')
df = df[['time', 'latitude', 'longitude', 'mag', 'place', 'depth', 'magType']].dropna()
print(f"✅ Loaded {len(df)} earthquake records!")

# Add a size column based on magnitude
df['size'] = df['mag'].apply(lambda x: max(5, x * 3))

# Create data source
source = ColumnDataSource(df)

# Create the map figure
p = figure(
    title="🌋 Earthquake Dashboard",
    x_axis_label="Longitude",
    y_axis_label="Latitude",
    width=1000,
    height=700,
    tools="pan,wheel_zoom,box_zoom,reset,save",
    toolbar_location="above"
)

# Plot earthquakes - FIXED: use column name for size
circles = p.scatter(
    x='longitude', 
    y='latitude', 
    size='size',  # Use column name instead of list
    source=source,
    color='red',
    alpha=0.6,
    line_color='darkred',
    line_width=1
)

# Add hover tool
hover = HoverTool(
    tooltips=[
        ("Location", "@place"),
        ("Magnitude", "@mag"),
        ("Depth", "@depth km"),
        ("Type", "@magType"),
        ("Coordinates", "(@latitude, @longitude)")
    ],
    mode='mouse'
)
p.add_tools(hover)

# Style the plot
p.title.text_font_size = "16pt"
p.background_fill_color = "#f8f9fa"
p.border_fill_color = "white"
p.xgrid.grid_line_color = None
p.ygrid.grid_line_color = None

# Create interactive controls
mag_slider = Slider(
    title="🔻 Minimum Magnitude", 
    start=0.0, 
    end=10.0, 
    value=0.0, 
    step=0.1,
    width=300
)

# Get unique magnitude types
mag_types = ["All Types"] + sorted(df['magType'].dropna().unique().tolist())
mag_type_select = Select(
    title="📊 Magnitude Type", 
    value="All Types", 
    options=mag_types,
    width=200
)

# Update function for interactivity
def update_data(attrname, old, new):
    min_mag = mag_slider.value
    selected_type = mag_type_select.value
    
    # Filter the data
    filtered_df = df[df['mag'] >= min_mag]
    
    if selected_type != "All Types":
        filtered_df = filtered_df[filtered_df['magType'] == selected_type]
    
    # Update the data source
    source.data = ColumnDataSource.from_df(filtered_df)
    
    # Update title with current count
    p.title.text = f"🌋 Earthquake Dashboard - Showing {len(filtered_df)} of {len(df)} earthquakes"

# Connect controls to update function
mag_slider.on_change('value', update_data)
mag_type_select.on_change('value', update_data)

# Create layout
controls = column(
    mag_slider,
    mag_type_select,
    sizing_mode="fixed",
    width=350
)

layout = row(controls, p)
curdoc().add_root(layout)
curdoc().title = "🌋 Real-Time Earthquake Dashboard"

print("🚀 Dashboard ready! Open http://localhost:5006 in your browser")
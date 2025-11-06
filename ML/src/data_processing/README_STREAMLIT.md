# Streamlit Dashboard for Railway Throughput Optimizer

## Setup

1. Install dependencies:
```bash
pip install -r requirements_streamlit.txt
```

## Running the Dashboard

1. Navigate to the data_processing directory:
```bash
cd ML/src/data_processing
```

2. Generate sample data (if not already done):
```bash
python csv_generator.py
```

3. Run the Streamlit dashboard:
```bash
streamlit run streamlit_dashboard.py
```

The dashboard will open in your browser automatically at `http://localhost:8501`

## Features

### 📊 Key Performance Indicators
- Total trains processed
- System efficiency score
- On-time rate percentage
- Average delay metrics
- Average speed

### 📈 Analytics Tabs

1. **Overview Tab**
   - Delay distribution pie chart
   - Event distribution bar chart
   - Performance metrics comparison
   - Conflict resolution statistics

2. **Train Types Tab**
   - Average delay by train type
   - Average speed by train type
   - On-time performance comparison
   - Detailed performance table

3. **Stations Tab**
   - Platform utilization by station
   - Average delay by station
   - Station capacity and occupancy
   - Detailed station statistics

4. **Lines Tab**
   - Train distribution across lines
   - On-time rate by line
   - Line efficiency comparison
   - Average delay and speed by line

5. **Speed Analysis Tab**
   - Speed statistics (avg, max, min, median)
   - Speed distribution histogram
   - Speed comparison by train type

6. **Raw Data Tab**
   - View optimized data
   - View input data
   - Download optimized CSV

## Enhanced ML Features

The ML optimizer now generates:
- **Train Type Performance**: Detailed breakdown by train type (Express, Superfast, Passenger, etc.)
- **Station Analytics**: Platform utilization, delays, and occupancy per station
- **Line Efficiency**: Performance metrics for each railway line
- **Speed Statistics**: Comprehensive speed analysis
- **Conflict Details**: Breakdown of conflict types
- **Efficiency Score**: Overall system efficiency calculation
- **Event Distribution**: Breakdown of train events (moving, halted, delayed, etc.)

## File Upload

You can upload your own CSV file through the sidebar, or use the default sample data.

## Requirements

- Python 3.8+
- streamlit
- pandas
- numpy
- plotly

Install all with:
```bash
pip install -r requirements_streamlit.txt
```


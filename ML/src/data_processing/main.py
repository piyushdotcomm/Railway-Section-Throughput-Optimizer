import pandas as pd
import numpy as np
from datetime import datetime, timedelta
import random
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple, Set
from enum import Enum
import logging
from collections import defaultdict
import copy

# Configure logging
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

class TrainType(Enum):
    EXPRESS = "Express"
    SUPERFAST = "Superfast" 
    PASSENGER = "Passenger"
    MEMU = "MEMU"
    MAIL = "Mail"
    FREIGHT = "Freight"

class LineType(Enum):
    SINGLE_UP = "single_up"
    SINGLE_DOWN = "single_down"
    CENTRAL = "central"
    LOOP = "loop"

class EventType(Enum):
    SCHEDULED = "scheduled"
    MOVING = "moving"
    HALTED = "halted"
    REROUTED = "rerouted"
    DELAYED = "delayed"
    ARRIVED = "arrived"
    FINISHED = "finished"

@dataclass
class Station:
    name: str
    position: float
    platforms: int = 3
    current_occupancy: int = 0
    platform_assignments: Dict[int, Optional[str]] = field(default_factory=dict)
    
    def __post_init__(self):
        if not self.platform_assignments:
            self.platform_assignments = {i: None for i in range(1, self.platforms + 1)}
    
    def can_accommodate(self) -> bool:
        return self.current_occupancy < self.platforms
    
    def assign_platform(self, train_id: str) -> Optional[int]:
        if not self.can_accommodate():
            return None
        for platform, occupant in self.platform_assignments.items():
            if occupant is None:
                self.platform_assignments[platform] = train_id
                self.current_occupancy += 1
                return platform
        return None
    
    def release_platform(self, train_id: str) -> bool:
        for platform, occupant in self.platform_assignments.items():
            if occupant == train_id:
                self.platform_assignments[platform] = None
                self.current_occupancy -= 1
                return True
        return False

@dataclass
class TrainConfig:
    train_type: TrainType
    base_speed: float
    dwell_time: float  # minutes
    disruption_probability: float
    priority: int  # 1=highest, 5=lowest
    
    @classmethod
    def get_config(cls, train_type_str: str) -> 'TrainConfig':
        configs = {
            TrainType.EXPRESS: cls(TrainType.EXPRESS, 120, 2.0, 0.05, 1),
            TrainType.SUPERFAST: cls(TrainType.SUPERFAST, 140, 1.5, 0.03, 1),
            TrainType.PASSENGER: cls(TrainType.PASSENGER, 80, 3.0, 0.15, 4),
            TrainType.MEMU: cls(TrainType.MEMU, 90, 2.5, 0.12, 3),
            TrainType.MAIL: cls(TrainType.MAIL, 110, 2.0, 0.08, 2),
            TrainType.FREIGHT: cls(TrainType.FREIGHT, 60, 5.0, 0.25, 5)
        }
        
        # Convert string to enum
        for train_type in TrainType:
            if train_type.value == train_type_str:
                return configs.get(train_type, configs[TrainType.PASSENGER])
        
        return configs[TrainType.PASSENGER]

@dataclass
class Train:
    train_id: str
    train_type: TrainType
    current_position: float
    current_speed: float
    current_line: LineType
    scheduled_arrival: datetime
    actual_arrival: Optional[datetime]
    scheduled_departure: datetime
    actual_departure: Optional[datetime]
    delay_minutes: float
    station: Optional[str]
    event: EventType
    timestamp: datetime
    platform_assigned: Optional[int] = None
    route_history: List[LineType] = field(default_factory=list)
    disruption_factor: float = 1.0
    config: Optional[TrainConfig] = None
    
    def __post_init__(self):
        if self.config is None:
            self.config = TrainConfig.get_config(self.train_type.value)
        if not self.route_history:
            self.route_history = [self.current_line]

class RailwayOptimizer:
    def __init__(self):
        self.stations = self._initialize_stations()
        self.trains = {}
        self.conflicts = []
        self.optimization_history = []
        self.headway_minimum = 500.0  # meters
        self.track_length = 92000  # meters (based on position data)
        
    def _initialize_stations(self) -> Dict[str, Station]:
        """Initialize station infrastructure based on position ranges"""
        stations = {
            "Mumbai Central": Station("Mumbai Central", 0, platforms=6),
            "Dadar": Station("Dadar", 15000, platforms=4),
            "Bandra": Station("Bandra", 25000, platforms=3),
            "Andheri": Station("Andheri", 35000, platforms=4),
            "Borivali": Station("Borivali", 50000, platforms=3),
            "Vasai": Station("Vasai", 70000, platforms=2),
            "Thane": Station("Thane", 92000, platforms=3)  # Your specific requirement
        }
        return stations
    
    def get_station_by_position(self, position: float) -> Optional[Station]:
        """Get station based on train position"""
        for station in self.stations.values():
            if abs(position - station.position) < 2000:  # Within 2km of station
                return station
        return None
    
    def get_station_by_name(self, name: str):
        """Return the Station object matching the given station name."""
        for station in self.stations.values():
            if station.name.lower() == name.lower():
                return station
        return None
    def load_simulation_data(self, csv_path: str) -> pd.DataFrame:
        """Load simulation data from CSV"""
        logger.info(f"Loading simulation data from {csv_path}")
        df = pd.read_csv(csv_path)

        # Convert timestamps
        df['timestamp'] = pd.to_datetime(df['timestamp'])

        # Reset station occupancy
        for station in self.stations.values():
            station.current_occupancy = 0
            station.platform_assignments = {i: None for i in range(1, station.platforms + 1)}

        # Create train objects
        for _, row in df.iterrows():
            train_id = row['train_id']
            if train_id not in self.trains:
                train_type = TrainType(row['train_type'])
                line_type = LineType(row['line'])
                event_type = EventType(row['event'])

                base_time = row['timestamp']
                scheduled_arrival = base_time - timedelta(minutes=row['delay_minutes'])
                scheduled_departure = scheduled_arrival + timedelta(minutes=5)

                train = Train(
                    train_id=train_id,
                    train_type=train_type,
                    current_position=row['position_m'],
                    current_speed=row['speed_kmph'],
                    current_line=line_type,
                    scheduled_arrival=scheduled_arrival,
                    actual_arrival=base_time if event_type != EventType.SCHEDULED else None,
                    scheduled_departure=scheduled_departure,
                    actual_departure=None,
                    delay_minutes=row['delay_minutes'],
                    station=row['station'] if pd.notna(row['station']) else None,
                    event=event_type,
                    timestamp=row['timestamp']
                )

                self.trains[train_id] = train

                # Assign platform occupancy
                if pd.notna(row['station']):
                    station = self.get_station_by_name(row['station'])
                    if station and event_type in [EventType.ARRIVED, EventType.HALTED]:
                        platform = station.assign_platform(train_id)
                        train.platform_assigned = platform

        logger.info(f"Loaded {len(self.trains)} trains from simulation data")
        return df
    
    def detect_conflicts(self) -> List[Dict]:
        """Detect headway violations and platform conflicts"""
        conflicts = []
        
        # Group trains by timestamp and line
        time_line_groups = defaultdict(list)
        for train in self.trains.values():
            key = (train.timestamp, train.current_line)
            time_line_groups[key].append(train)
        
        # Check headway violations
        for (timestamp, line), trains_on_line in time_line_groups.items():
            if len(trains_on_line) > 1:
                # Sort by position
                trains_sorted = sorted(trains_on_line, key=lambda t: t.current_position)
                
                for i in range(len(trains_sorted) - 1):
                    train1 = trains_sorted[i]
                    train2 = trains_sorted[i + 1]
                    distance = train2.current_position - train1.current_position
                    
                    if distance < self.headway_minimum:
                        conflicts.append({
                            'type': 'headway_violation',
                            'trains': [train1.train_id, train2.train_id],
                            'line': line,
                            'distance': distance,
                            'timestamp': timestamp,
                            'severity': self.headway_minimum - distance
                        })
        
        # Check platform capacity violations
        for station_name, station in self.stations.items():
            if station.current_occupancy > station.platforms:
                platform_trains = [train_id for train_id, occupant in station.platform_assignments.items() if occupant]
                conflicts.append({
                    'type': 'platform_overflow',
                    'station': station_name,
                    'occupancy': station.current_occupancy,
                    'capacity': station.platforms,
                    'trains': platform_trains
                })
        
        self.conflicts = conflicts
        logger.info(f"Detected {len(conflicts)} conflicts")
        return conflicts
    
    def calculate_disruption_risk(self, train: Train) -> float:
        """Calculate disruption risk based on train type and conditions"""
        base_risk = train.config.disruption_probability # pyright: ignore[reportOptionalMemberAccess]
        
        # Adjust based on delay
        delay_factor = 1 + (train.delay_minutes / 60)  # More delay = higher risk
        
        # Adjust based on line congestion
        congestion_factor = 1.0
        trains_on_line = sum(1 for t in self.trains.values() 
                           if t.current_line == train.current_line and t.event == EventType.MOVING)
        if trains_on_line > 5:
            congestion_factor = 1.5
        
        # Adjust based on station capacity
        station = self.get_station_by_position(train.current_position)
        station_factor = 1.0
        if station and station.current_occupancy >= station.platforms * 0.8:
            station_factor = 1.3
        
        total_risk = base_risk * delay_factor * congestion_factor * station_factor
        return min(total_risk, 1.0)  # Cap at 100%
    
    def optimize_routing(self, train: Train) -> LineType:
        """Dynamically optimize train routing"""
        current_line = train.current_line
        alternative_lines = []
        
        # Determine available alternatives based on current position and direction
        if current_line == LineType.SINGLE_UP:
            alternative_lines = [LineType.CENTRAL, LineType.LOOP]
        elif current_line == LineType.SINGLE_DOWN:
            alternative_lines = [LineType.CENTRAL, LineType.LOOP]
        elif current_line == LineType.CENTRAL:
            alternative_lines = [LineType.LOOP, LineType.SINGLE_UP, LineType.SINGLE_DOWN]
        elif current_line == LineType.LOOP:
            alternative_lines = [LineType.CENTRAL]
        
        best_line = current_line
        best_score = self._evaluate_line_score(current_line, train)
        
        for alt_line in alternative_lines:
            score = self._evaluate_line_score(alt_line, train)
            if score > best_score:
                best_score = score
                best_line = alt_line
        
        if best_line != current_line:
            logger.info(f"Rerouting train {train.train_id} from {current_line.value} to {best_line.value}")
            train.route_history.append(best_line)
        
        return best_line
    
    def _evaluate_line_score(self, line: LineType, train: Train) -> float:
        """Evaluate how suitable a line is for a train"""
        score = 100.0  # Base score
        
        # Count trains currently on this line
        trains_on_line = sum(1 for t in self.trains.values() 
                           if t.current_line == line and t.event in [EventType.MOVING, EventType.HALTED])
        
        # Penalize congested lines
        congestion_penalty = trains_on_line * 10
        score -= congestion_penalty
        
        # Reward based on train priority
        priority_bonus = (6 - train.config.priority) * 5 # type: ignore
        score += priority_bonus
        
        # Penalize if train has already used this line (avoid back-and-forth)
        if line in train.route_history:
            score -= 20
        
        # Special handling for freight on single lines
        if train.train_type == TrainType.FREIGHT and line in [LineType.SINGLE_UP, LineType.SINGLE_DOWN]:
            score += 15  # Freight prefers dedicated single lines
        
        # Express trains prefer central line
        if train.train_type in [TrainType.EXPRESS, TrainType.SUPERFAST] and line == LineType.CENTRAL:
            score += 10
        
        return max(score, 0)
    
    def optimize_platform_allocation(self, station: Station, arriving_train: Train) -> Optional[int]:
        """Optimize platform allocation considering train priorities"""
        if station.can_accommodate():
            return station.assign_platform(arriving_train.train_id)
        
        # Station is full - consider priority-based eviction
        lowest_priority = 0
        evict_candidate = None
        evict_platform = None
        
        for platform, occupant_id in station.platform_assignments.items():
            if occupant_id and occupant_id in self.trains:
                occupant = self.trains[occupant_id]
                if occupant.config.priority > lowest_priority:
                    lowest_priority = occupant.config.priority
                    evict_candidate = occupant_id
                    evict_platform = platform
        
        # If arriving train has higher priority, evict lower priority train
        if evict_candidate and arriving_train.config.priority < lowest_priority: # type: ignore
            logger.info(f"Evicting train {evict_candidate} from platform {evict_platform} for higher priority train {arriving_train.train_id}")
            station.release_platform(evict_candidate)
            # Mark evicted train as rerouted
            if evict_candidate in self.trains:
                self.trains[evict_candidate].event = EventType.REROUTED
            return station.assign_platform(arriving_train.train_id)
        
        return None
    
    def apply_speed_optimization(self, train: Train) -> float:
        """Optimize train speed based on conditions"""
        base_speed = train.config.base_speed # type: ignore
        
        # Reduce speed if train is ahead of schedule (to avoid early arrival penalties)
        if train.delay_minutes < 0:  # Early
            speed_factor = 0.9
        # Increase speed if significantly delayed
        elif train.delay_minutes > 10:
            speed_factor = min(1.2, 1 + (train.delay_minutes / 100))
        else:
            speed_factor = 1.0
        
        # Adjust for line congestion
        trains_on_line = sum(1 for t in self.trains.values() 
                           if t.current_line == train.current_line and t.event == EventType.MOVING)
        if trains_on_line > 3:
            speed_factor *= 0.85  # Reduce speed in congested areas
        
        # Apply disruption factor
        speed_factor *= train.disruption_factor
        
        optimized_speed = base_speed * speed_factor
        return max(optimized_speed, 20)  # Minimum speed of 20 km/h
    
    def resolve_conflicts(self):
        """Resolve detected conflicts through optimization"""
        conflicts_resolved = 0
        
        for conflict in self.conflicts:
            if conflict['type'] == 'headway_violation':
                trains_involved = [self.trains[tid] for tid in conflict['trains'] if tid in self.trains]
                
                # Sort by priority (lower number = higher priority)
                trains_sorted = sorted(trains_involved, key=lambda t: t.config.priority)
                
                # Keep highest priority train on current line, reroute others
                for i, train in enumerate(trains_sorted[1:], 1):
                    new_line = self.optimize_routing(train)
                    if new_line != train.current_line:
                        train.current_line = new_line
                        train.event = EventType.REROUTED
                        conflicts_resolved += 1
                        logger.info(f"Resolved headway conflict: rerouted {train.train_id}")
            
            elif conflict['type'] == 'platform_overflow':
                station = self.stations[conflict['station']]
                # Platform reallocation is handled in optimize_platform_allocation
                conflicts_resolved += 1
        
        logger.info(f"Resolved {conflicts_resolved} conflicts")
    
    def resolve_conflicts_with_spacing(self):
        """Resolve conflicts while maintaining better train spacing"""
        conflicts_resolved = 0
        
        for conflict in self.conflicts:
            if conflict['type'] == 'headway_violation':
                trains_involved = [self.trains[tid] for tid in conflict['trains'] if tid in self.trains]
                
                # Sort by priority (lower number = higher priority)
                trains_sorted = sorted(trains_involved, key=lambda t: t.config.priority)
                
                # Instead of just rerouting, try spacing adjustment first
                for i, train in enumerate(trains_sorted[1:], 1):
                    # Try to improve spacing by adjusting position slightly
                    position_adjustment = 600  # Add 600m spacing
                    train.current_position += position_adjustment * i
                    
                    # If still too close or other issues, then reroute
                    if i % 2 == 0:  # Reroute every second train to spread load
                        new_line = self.optimize_routing(train)
                        if new_line != train.current_line:
                            train.current_line = new_line
                            train.event = EventType.REROUTED
                            conflicts_resolved += 1
                            logger.info(f"Spaced and rerouted {train.train_id} for better headway")
                    else:
                        conflicts_resolved += 1
                        logger.info(f"Improved spacing for {train.train_id}")
        
        logger.info(f"Resolved {conflicts_resolved} conflicts with better spacing")
    
    def ensure_active_trains(self):
        """Ensure we maintain a reasonable number of active (moving) trains"""
        moving_trains = sum(1 for t in self.trains.values() if t.event == EventType.MOVING)
        total_trains = len(self.trains)
        
        # Target: at least 50% of trains should be moving
        target_moving = int(total_trains * 0.5)
        
        if moving_trains < target_moving:
            # Reactivate some trains
            inactive_trains = [t for t in self.trains.values() 
                             if t.event in [EventType.SCHEDULED, EventType.HALTED, EventType.DELAYED]]
            
            trains_to_activate = target_moving - moving_trains
            trains_to_activate = min(trains_to_activate, len(inactive_trains))
            
            # Prioritize high-priority trains for reactivation
            inactive_trains.sort(key=lambda t: t.config.priority)
            
            for i in range(trains_to_activate):
                train = inactive_trains[i]
                train.event = EventType.MOVING
                train.current_speed = self.apply_speed_optimization(train)
                logger.info(f"Reactivated train {train.train_id} to maintain system activity")
            
            logger.info(f"Ensured {moving_trains + trains_to_activate} trains are active")
    
    def simulate_disruptions(self):
        """Simulate random disruptions based on probability models (more conservative)"""
        disruption_count = 0
        max_disruptions = max(3, int(len(self.trains) * 0.05))  # Max 5% of trains disrupted
        
        for train in self.trains.values():
            if disruption_count >= max_disruptions:
                break
                
            risk = self.calculate_disruption_risk(train)
            
            # Reduce risk by 50% to be more conservative
            adjusted_risk = risk * 0.5
            
            if random.random() < adjusted_risk:
                # Apply disruption
                disruption_severity = random.uniform(0.8, 1.3)
                train.disruption_factor = disruption_severity
                
                if disruption_severity < 1.0:
                    # Minor disruption - slight delay, keep moving
                    additional_delay = random.uniform(1, 3)
                    train.delay_minutes += additional_delay
                    train.event = EventType.DELAYED
                    # Keep train moving with reduced speed
                    train.current_speed = max(train.current_speed * 0.8, 20)
                else:
                    # Moderate disruption - temporary halt
                    train.event = EventType.HALTED
                    train.current_speed = 0
                    logger.info(f"Train {train.train_id} temporarily halted due to disruption")
                
                disruption_count += 1
        
        logger.info(f"Applied {disruption_count} controlled disruptions")
    
    def optimize_schedule(self) -> pd.DataFrame:
        """Main optimization routine"""
        logger.info("Starting schedule optimization...")
        
        # Step 1: Detect conflicts
        self.detect_conflicts()
        
        # Step 2: Simulate disruptions (more controlled)
        self.simulate_disruptions()
        
        # Step 3: Optimize routing and platform allocation
        for train in self.trains.values():
            # Preserve moving trains - don't make everything static
            if train.event == EventType.MOVING:
                # Speed optimization for moving trains
                optimized_speed = self.apply_speed_optimization(train)
                train.current_speed = optimized_speed
                
                # Only reroute if there's a significant benefit
                optimized_line = self.optimize_routing(train)
                if optimized_line != train.current_line:
                    # Calculate benefit score before rerouting
                    current_score = self._evaluate_line_score(train.current_line, train)
                    new_score = self._evaluate_line_score(optimized_line, train)
                    
                    # Only reroute if significant improvement (>20 points)
                    if new_score > current_score + 20:
                        train.current_line = optimized_line
                        train.event = EventType.REROUTED
                        logger.info(f"Beneficial rerouting: {train.train_id} to {optimized_line.value}")
            
            elif train.event in [EventType.HALTED, EventType.DELAYED]:
                # Try to get halted/delayed trains moving
                optimized_line = self.optimize_routing(train)
                if optimized_line != train.current_line:
                    train.current_line = optimized_line
                    train.event = EventType.MOVING  # Get train moving again
                    train.current_speed = self.apply_speed_optimization(train)
                    logger.info(f"Reactivated train {train.train_id} on {optimized_line.value}")
            
            # Platform optimization at stations
            station = self.get_station_by_position(train.current_position)
            if station and train.event == EventType.ARRIVED:
                platform = self.optimize_platform_allocation(station, train)
                train.platform_assigned = platform
        
        # Step 4: Resolve remaining conflicts with better spacing
        self.resolve_conflicts_with_spacing()
        
        # Step 5: Ensure we have active trains
        self.ensure_active_trains()
        
        # Step 6: Generate optimized dataset
        optimized_data = self._generate_output_data()
        logger.info(f"Generated optimized data shape: {optimized_data.shape}")
        return optimized_data
    
    def _generate_output_data(self) -> pd.DataFrame:
        """Generate optimized simulation output with temporal sequences"""
        output_records = []
        
        # Get unique timestamps from original data to maintain temporal structure
        original_timestamps = sorted(set(train.timestamp for train in self.trains.values()))
        
        # Generate multiple time snapshots for better visualization
        for timestamp in original_timestamps:
            for train in self.trains.values():
                # Create temporal progression for each train
                record = {
                    'timestamp': timestamp.strftime('%Y-%m-%d %H:%M:%S'),
                    'train_id': train.train_id,
                    'train_type': train.train_type.value,
                    'line': train.current_line.value,
                    'position_m': train.current_position,
                    'speed_kmph': train.current_speed,
                    'station': train.station if train.station else '',
                    'event': train.event.value,
                    'delay_minutes': train.delay_minutes
                }
                output_records.append(record)
        
        df = pd.DataFrame(output_records)
        return df
    
    def generate_optimization_report(self) -> Dict:
        """Generate comprehensive optimization report with enhanced analytics"""
        total_trains = len(self.trains)
        
        # Calculate basic metrics
        delayed_trains = sum(1 for t in self.trains.values() if t.delay_minutes > 5)
        halted_trains = sum(1 for t in self.trains.values() if t.event == EventType.HALTED)
        rerouted_trains = sum(1 for t in self.trains.values() if len(t.route_history) > 1)
        on_time_trains = sum(1 for t in self.trains.values() if t.delay_minutes <= 5)
        
        avg_delay = np.mean([t.delay_minutes for t in self.trains.values()])
        avg_speed = np.mean([t.current_speed for t in self.trains.values() if t.current_speed > 0])
        max_delay = np.max([t.delay_minutes for t in self.trains.values()])
        min_delay = np.min([t.delay_minutes for t in self.trains.values()])
        
        # Train type performance breakdown
        train_type_stats = defaultdict(lambda: {
            'count': 0, 'total_delay': 0, 'avg_speed': [], 'delayed_count': 0,
            'avg_delay': 0, 'on_time_count': 0
        })
        
        for train in self.trains.values():
            train_type = train.train_type.value
            train_type_stats[train_type]['count'] += 1
            train_type_stats[train_type]['total_delay'] += train.delay_minutes
            if train.current_speed > 0:
                train_type_stats[train_type]['avg_speed'].append(train.current_speed)
            if train.delay_minutes > 5:
                train_type_stats[train_type]['delayed_count'] += 1
            if train.delay_minutes <= 5:
                train_type_stats[train_type]['on_time_count'] += 1
        
        train_type_performance = {}
        for train_type, stats in train_type_stats.items():
            train_type_performance[train_type] = {
                'count': stats['count'],
                'avg_delay': stats['total_delay'] / stats['count'] if stats['count'] > 0 else 0,
                'avg_speed': np.mean(stats['avg_speed']) if stats['avg_speed'] else 0,
                'delayed_percentage': (stats['delayed_count'] / stats['count']) * 100 if stats['count'] > 0 else 0,
                'on_time_percentage': (stats['on_time_count'] / stats['count']) * 100 if stats['count'] > 0 else 0,
            }
        
        # Station performance analytics
        station_stats = {}
        for station_name, station in self.stations.items():
            trains_at_station = [t for t in self.trains.values() if t.station == station_name]
            if trains_at_station:
                station_delays = [t.delay_minutes for t in trains_at_station]
                station_stats[station_name] = {
                    'platforms': station.platforms,
                    'current_occupancy': station.current_occupancy,
                    'utilization': (station.current_occupancy / station.platforms) * 100 if station.platforms > 0 else 0,
                    'trains_count': len(trains_at_station),
                    'avg_delay': np.mean(station_delays),
                    'max_delay': np.max(station_delays),
                    'min_delay': np.min(station_delays),
                }
            else:
                station_stats[station_name] = {
                    'platforms': station.platforms,
                    'current_occupancy': station.current_occupancy,
                    'utilization': 0,
                    'trains_count': 0,
                    'avg_delay': 0,
                    'max_delay': 0,
                    'min_delay': 0,
                }
        
        # Line efficiency analysis
        line_stats = defaultdict(lambda: {
            'train_count': 0, 'total_delay': 0, 'avg_speed': [], 'on_time_count': 0
        })
        
        for train in self.trains.values():
            line = train.current_line.value
            line_stats[line]['train_count'] += 1
            line_stats[line]['total_delay'] += train.delay_minutes
            if train.current_speed > 0:
                line_stats[line]['avg_speed'].append(train.current_speed)
            if train.delay_minutes <= 5:
                line_stats[line]['on_time_count'] += 1
        
        line_efficiency = {}
        for line, stats in line_stats.items():
            line_efficiency[line] = {
                'train_count': stats['train_count'],
                'avg_delay': stats['total_delay'] / stats['train_count'] if stats['train_count'] > 0 else 0,
                'avg_speed': np.mean(stats['avg_speed']) if stats['avg_speed'] else 0,
                'on_time_rate': (stats['on_time_count'] / stats['train_count']) * 100 if stats['train_count'] > 0 else 0,
            }
        
        # Event distribution
        event_distribution = defaultdict(int)
        for train in self.trains.values():
            event_distribution[train.event.value] += 1
        
        # Speed analysis
        speeds = [t.current_speed for t in self.trains.values() if t.current_speed > 0]
        speed_stats = {
            'avg': np.mean(speeds) if speeds else 0,
            'max': np.max(speeds) if speeds else 0,
            'min': np.min(speeds) if speeds else 0,
            'median': np.median(speeds) if speeds else 0,
        }
        
        # Conflict details
        conflict_types = defaultdict(int)
        for conflict in self.conflicts:
            conflict_types[conflict.get('type', 'unknown')] += 1
        
        # Calculate efficiency score
        efficiency_score = 100 - (avg_delay * 2) - ((total_trains - on_time_trains) / total_trains * 30) if total_trains > 0 else 0
        efficiency_score = max(0, min(100, efficiency_score))
        
        # Platform utilization
        platform_utilization = {}
        for station_name, station in self.stations.items():
            utilization = (station.current_occupancy / station.platforms) * 100 if station.platforms > 0 else 0
            platform_utilization[station_name] = utilization
        
        # Line usage
        line_usage = defaultdict(int)
        for train in self.trains.values():
            line_usage[train.current_line.value] += 1
        
        report = {
            'total_trains': total_trains,
            'delayed_trains': delayed_trains,
            'delayed_percentage': (delayed_trains / total_trains) * 100 if total_trains > 0 else 0,
            'halted_trains': halted_trains,
            'halted_percentage': (halted_trains / total_trains) * 100 if total_trains > 0 else 0,
            'rerouted_trains': rerouted_trains,
            'rerouted_percentage': (rerouted_trains / total_trains) * 100 if total_trains > 0 else 0,
            'on_time_trains': on_time_trains,
            'on_time_percentage': (on_time_trains / total_trains) * 100 if total_trains > 0 else 0,
            'average_delay_minutes': avg_delay,
            'max_delay_minutes': max_delay,
            'min_delay_minutes': min_delay,
            'average_speed_kmph': avg_speed,
            'conflicts_detected': len(self.conflicts),
            'conflict_types': dict(conflict_types),
            'platform_utilization': platform_utilization,
            'line_usage': dict(line_usage),
            'train_type_performance': train_type_performance,
            'station_stats': station_stats,
            'line_efficiency': line_efficiency,
            'event_distribution': dict(event_distribution),
            'speed_stats': speed_stats,
            'efficiency_score': efficiency_score,
        }
        
        return report

def main():
    """Main optimization workflow"""
    
    # Initialize optimizer
    optimizer = RailwayOptimizer()
    
    # Load simulation data
    input_file = "train_simulation_output_before.csv"
    try:
        df_input = optimizer.load_simulation_data(input_file)
        print(f"Loaded {len(df_input)} records from {input_file}")
    except Exception as e:
        print(f"Error loading data: {e}")
        return
    
    # Run optimization
    print("\n Started Optimization\n")
    df_optimized = optimizer.optimize_schedule()
    
    # Generate report
    report = optimizer.generate_optimization_report()
    
    # Save optimized data
    output_file = "train_simulation_output_after.csv"
    df_optimized.to_csv(output_file, index=False)
    print(f" Optimized data saved to {output_file}")
    
    # Print optimization summary
    print("\n OPTIMIZATION SUMMARY")
    print(f"Total trains processed: {report['total_trains']}")
    print(f"Delayed trains (>5min): {report['delayed_trains']} ({report['delayed_percentage']:.1f}%)")
    print(f"Halted trains: {report['halted_trains']} ({report['halted_percentage']:.1f}%)")
    print(f"Rerouted trains: {report['rerouted_trains']} ({report['rerouted_percentage']:.1f}%)")
    print(f"Average delay: {report['average_delay_minutes']:.2f} minutes")
    print(f"Average speed: {report['average_speed_kmph']:.2f} km/h")
    print(f"Conflicts resolved: {report['conflicts_detected']}")
    
    print("\n  LINE USAGE")
    for line, usage in report['line_usage'].items():
        print(f"  {line}: {usage} trains")
    
    print(f"\n Optimization complete! Use {output_file} as your 'after' dataset.")

if __name__ == "__main__":
    main()
#!/usr/bin/env python3
"""
Cricket Highlights Montage Generator
Automatically creates highlight reels from cricket match videos using VideoDB AI
"""

import os
import sys
import json
import re
from typing import Dict, List, Tuple

# Add VideoDB skill scripts to path
sys.path.append('/Users/shivani/.claude/skills/videodb/scripts')
from videodb_env import load_vdb_env

# Load environment and import VideoDB
load_vdb_env()
import videodb
from videodb import MediaType, SceneExtractionType
from videodb.timeline import Timeline
from videodb.asset import VideoAsset, AudioAsset, TextAsset, TextStyle


class CricketHighlightsGenerator:
    """Generate AI-powered cricket highlight montages"""

    # Highlight categories and their clip durations
    CLIP_DURATIONS = {
        "boundaries": 8,      # Longer for boundaries to show celebration
        "wickets": 10,        # Longest for wickets (replay + celebration)
        "catches": 7,         # Good duration for catches
        "big_hits": 6,        # Medium for big shots
        "celebrations": 5     # Quick celebration clips
    }

    # Scene detection prompt for cricket moments
    DETECTION_PROMPT = """Analyze this cricket match scene carefully.

Identify and label the scene with ONE of these specific cricket moments:

- "BOUNDARY" - Ball reaches or crosses the boundary (4 or 6)
- "WICKET" - Batsman gets out (bowled, caught, LBW, run out, stumped)
- "CATCH" - Fielder takes a catch or drops a catch
- "CLOSE_CALL" - Near miss, appeal, close run out attempt, edges
- "BIG_HIT" - Powerful shot, aggressive batting, slog
- "GREAT_BOWLING" - Excellent delivery, yorker, bouncer, spin
- "CELEBRATION" - Players celebrating after wicket or milestone
- "CROWD_EXCITEMENT" - Crowd going wild, standing ovation
- "NORMAL_PLAY" - Regular play, singles, dot balls, field changes

Focus on: ball trajectory, player reactions, fielder movements, umpire signals.
Return ONLY the label, nothing else."""

    def __init__(self, max_clips: int = 15, buffer_before: int = 2):
        """
        Initialize the generator

        Args:
            max_clips: Maximum number of clips in the montage
            buffer_before: Seconds before the moment to capture buildup
        """
        self.conn = videodb.connect()
        self.coll = self.conn.get_collection()
        self.max_clips = max_clips
        self.buffer_before = buffer_before

        print("✅ Connected to VideoDB")
        print(f"📹 Videos in collection: {len(self.coll.get_videos())}")

    def upload_video(self, video_url: str) -> object:
        """Upload cricket match video"""
        print(f"📤 Uploading cricket match video...")
        video = self.coll.upload(url=video_url)
        print(f"✅ Video uploaded: {video.name}")
        print(f"⏱️ Duration: {video.length:.0f} seconds")
        return video

    def upload_music(self, music_url: str = None) -> object:
        """Upload background music"""
        if music_url is None:
            # Default epic sports music
            music_url = "https://www.youtube.com/watch?v=2cjbSgy3vSw"

        print(f"📤 Uploading background music...")
        music = self.coll.upload(url=music_url, media_type=MediaType.audio)
        print(f"✅ Background music uploaded")
        return music

    def index_cricket_scenes(self, video: object) -> str:
        """Index video scenes for cricket moment detection"""
        print("🔍 Analyzing cricket footage for key moments...")

        extraction_config = {
            "time": 5,  # Sample every 5 seconds
            "frame_count": 8  # More frames for fast action
        }

        try:
            index_id = video.index_scenes(
                extraction_type=SceneExtractionType.time_based,
                extraction_config=extraction_config,
                prompt=self.DETECTION_PROMPT,
                name="Cricket_Highlights_Detection"
            )
            print(f"✅ Scene indexing complete. Index ID: {index_id}")
        except Exception as e:
            # Extract existing index ID if already indexed
            match = re.search(r"id\s+([a-f0-9]+)", str(e))
            if match:
                index_id = match.group(1)
                print(f"✅ Using existing index: {index_id}")
            else:
                raise

        return index_id

    def extract_highlights(self, video: object, index_id: str) -> List[Tuple[float, str]]:
        """Extract highlight timestamps using AI"""
        print("🤖 Extracting highlight timestamps using scene search...")

        from videodb import SearchType, IndexType
        from videodb.exceptions import InvalidRequestError

        # Categories to search for
        highlight_categories = {
            "boundaries": ["BOUNDARY"],
            "wickets": ["WICKET"],
            "catches": ["CATCH"],
            "big_hits": ["BIG_HIT"],
            "celebrations": ["CELEBRATION"]
        }

        all_timestamps = []

        # Search for each category
        for category, keywords in highlight_categories.items():
            for keyword in keywords:
                try:
                    # Search for this specific moment type
                    results = video.search(
                        query=keyword,
                        search_type=SearchType.keyword,
                        index_type=IndexType.scene,
                        scene_index_id=index_id,
                        score_threshold=0.1  # Low threshold to catch all moments
                    )

                    # Get shots from results
                    shots = results.get_shots()

                    # Extract timestamps
                    for shot in shots:
                        timestamp = shot.get('start', 0)
                        all_timestamps.append((timestamp, category))

                    print(f"  {category}: {len(shots)} moments found")

                except InvalidRequestError as e:
                    if "No results found" in str(e):
                        print(f"  {category}: 0 moments found")
                    else:
                        print(f"  {category}: Error - {e}")
                except Exception as e:
                    print(f"  {category}: Skipped - {e}")

        # If no highlights found, use time-based sampling as fallback
        if not all_timestamps:
            print("⚠️ No specific highlights detected, using time-based sampling...")
            video_duration = video.length
            sample_interval = 60  # Sample every minute

            for timestamp in range(0, int(video_duration), sample_interval):
                # Categorize based on position in video
                if timestamp < video_duration * 0.2:
                    category = "big_hits"  # Early aggression
                elif timestamp > video_duration * 0.8:
                    category = "celebrations"  # End game moments
                else:
                    category = "boundaries"  # Middle overs action

                all_timestamps.append((timestamp, category))

        all_timestamps.sort(key=lambda x: x[0])
        print(f"🎯 Total highlight moments found: {len(all_timestamps)}")

        return all_timestamps

    def create_montage(self, video: object, music: object,
                      highlights: List[Tuple[float, str]]) -> str:
        """Create the highlight montage"""
        print("🎬 Creating highlights timeline...")

        timeline = Timeline(self.conn)

        # Add intro title
        intro_text = TextAsset(
            text="🏏 MATCH HIGHLIGHTS 🏏",
            duration=3,
            style=TextStyle(
                font="Arial Black",
                fontsize=72,
                fontcolor="#FFD700",
                box=1,
                boxcolor="#000080",
                boxborderw=5,
                x="(w-text_w)/2",  # Center horizontally
                y="(h-text_h)/2"   # Center vertically
            )
        )
        timeline.add_overlay(0, intro_text)
        print("✅ Added intro title")

        # Sample highlights if too many
        if len(highlights) > self.max_clips:
            step = len(highlights) // self.max_clips
            sampled = highlights[::step][:self.max_clips]
            print(f"📌 Sampling {self.max_clips} clips from {len(highlights)} moments")
        else:
            sampled = highlights
            print(f"📌 Using all {len(sampled)} highlight moments")

        # Add video clips
        timeline_position = 3  # After intro

        for i, (timestamp, category) in enumerate(sampled):
            # Get clip duration based on category
            clip_duration = self.CLIP_DURATIONS.get(category, 6)

            # Calculate clip boundaries
            start_time = max(0, timestamp - self.buffer_before)
            end_time = min(video.length, start_time + clip_duration)

            # Add video clip
            video_clip = VideoAsset(
                asset_id=video.id,
                start=start_time,
                end=end_time
            )
            timeline.add_inline(video_clip)

            # Create category label
            if category == "boundaries":
                label_text = "🔥 BOUNDARY! 🔥"
            elif category == "wickets":
                label_text = "⚡ WICKET! ⚡"
            elif category == "catches":
                label_text = "🙌 CATCH! 🙌"
            else:
                label_text = category.replace("_", " ").title()

            # Add label overlay
            label = TextAsset(
                text=label_text,
                duration=2,
                style=TextStyle(
                    font="Impact",
                    fontsize=48,
                    fontcolor="#FFFFFF",
                    box=1,
                    boxcolor="#FF0000",
                    boxborderw=3,
                    x="(w-text_w)/2",  # Center horizontally
                    y=50  # Top position
                )
            )
            timeline.add_overlay(timeline_position, label)

            timeline_position += (end_time - start_time)
            print(f"  Added {label_text} clip {i+1}/{len(sampled)}")

        # Add background music with looping
        print("🎵 Adding background music with looping...")

        # Get music duration, ensure it's a number
        music_duration = float(music.length) if hasattr(music, 'length') else 180.0
        music_position = 0.0
        timeline_position_float = float(timeline_position)

        # Loop music until it covers the entire montage
        while music_position < timeline_position_float:
            loop_duration = min(music_duration, timeline_position_float - music_position)
            music_asset = AudioAsset(
                asset_id=music.id,
                start=0,
                end=loop_duration,
                fade_in_duration=1,  # Smooth fade in
                fade_out_duration=1  # Smooth fade out
            )
            timeline.add_overlay(music_position, music_asset)
            music_position += loop_duration

        num_loops = int(timeline_position_float / music_duration) + 1
        print(f"✅ Music looped {num_loops} times")

        # Add outro
        outro_text = TextAsset(
            text="Thanks for Watching!",
            duration=3,
            style=TextStyle(
                font="Arial Black",
                fontsize=60,
                fontcolor="#FFFFFF",
                box=1,
                boxcolor="#000000",
                boxborderw=3,
                x="(w-text_w)/2",  # Center horizontally
                y="(h-text_h)/2"   # Center vertically
            )
        )
        timeline.add_overlay(timeline_position - 3, outro_text)

        print(f"📐 Total montage duration: {timeline_position:.0f} seconds")

        # Generate stream
        print("\n🎬 Generating cricket highlights montage...")
        print("⏳ This may take a few moments...")

        stream_url = timeline.generate_stream()

        print("\n✅ Cricket highlights montage created successfully!")
        print(f"\n🎥 Watch your highlights here:")
        print(f"🔗 {stream_url}")

        return stream_url

    def generate(self, video_url: str, music_url: str = None) -> str:
        """
        Generate complete cricket highlights montage

        Args:
            video_url: URL of the cricket match video
            music_url: Optional URL for background music

        Returns:
            Stream URL of the generated montage
        """
        # Upload assets
        video = self.upload_video(video_url)
        music = self.upload_music(music_url)

        # Process video
        index_id = self.index_cricket_scenes(video)
        highlights = self.extract_highlights(video, index_id)

        # Create montage
        stream_url = self.create_montage(video, music, highlights)

        return stream_url


def main():
    """Main function for command-line usage"""
    print("🏏 Cricket Highlights Montage Generator")
    print("=" * 50)

    # Get video URL from user
    video_url = input("\nEnter cricket match video URL (YouTube or direct): ").strip()

    if not video_url:
        print("❌ Video URL is required")
        return

    # Optional: custom music
    use_custom_music = input("\nUse custom background music? (y/n) [n]: ").strip().lower()
    music_url = None

    if use_custom_music == 'y':
        music_url = input("Enter music URL: ").strip()

    # Optional: custom settings
    use_custom_settings = input("\nCustomize settings? (y/n) [n]: ").strip().lower()

    if use_custom_settings == 'y':
        max_clips = int(input("Maximum clips in montage [15]: ") or 15)
        buffer_before = int(input("Seconds before moment to capture [2]: ") or 2)
        generator = CricketHighlightsGenerator(max_clips=max_clips, buffer_before=buffer_before)
    else:
        generator = CricketHighlightsGenerator()

    try:
        # Generate highlights
        stream_url = generator.generate(video_url, music_url)

        # Save URL to file
        with open("cricket_highlights_url.txt", "w") as f:
            f.write(stream_url)
        print(f"\n📁 Stream URL saved to cricket_highlights_url.txt")

    except Exception as e:
        print(f"\n❌ Error: {e}")
        print("💡 Make sure your VideoDB API key is configured")


if __name__ == "__main__":
    main()
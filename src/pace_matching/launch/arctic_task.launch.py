#!/usr/bin/env python3
from launch import LaunchDescription
from launch.actions import IncludeLaunchDescription
from launch.launch_description_sources import PythonLaunchDescriptionSource
from launch.substitutions import PathJoinSubstitution
from launch_ros.substitutions import FindPackageShare


def generate_launch_description():
    return LaunchDescription([
        IncludeLaunchDescription(
            PythonLaunchDescriptionSource(PathJoinSubstitution([
                FindPackageShare('pace_matching'), 'launch',
                'pace_matching.launch.py'])),
            launch_arguments={'task_name': 'task3',
                              'reply_temperature': '0.4',
                              'use_echo_cancel': 'true'}.items()),
    ])

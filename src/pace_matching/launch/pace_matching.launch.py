#!/usr/bin/env python3
from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument, ExecuteProcess, SetEnvironmentVariable
from launch.conditions import IfCondition
from launch.substitutions import LaunchConfiguration, PythonExpression
from launch_ros.actions import Node


def generate_launch_description():
    args = [
        DeclareLaunchArgument('condition'),
        DeclareLaunchArgument('task_name', default_value=''),
        DeclareLaunchArgument('allow_human_barge_in', default_value='true'),
        DeclareLaunchArgument('response_model', default_value='gpt-5.4-mini'),
        DeclareLaunchArgument('turn_silence_s', default_value='0.7'),
        DeclareLaunchArgument('incomplete_extend_s', default_value='1.5'),
        DeclareLaunchArgument('verdict_hold_budget_s', default_value='0.9'),
        DeclareLaunchArgument(
            'smart_turn_model',
            default_value='/root/m_ws/src/audio_processing/models/smart-turn-v3.2-cpu.onnx'),
        DeclareLaunchArgument('streaming_vad', default_value='true'),
        DeclareLaunchArgument('vad_hangover_s', default_value='0.5'),
        DeclareLaunchArgument('asr_pre_buffer_s', default_value='4.0'),
        DeclareLaunchArgument('echo_ngram_filter', default_value='true'),
        DeclareLaunchArgument('null_sink', default_value='false'),
        DeclareLaunchArgument('alsa_card', default_value='2'),
        DeclareLaunchArgument('use_echo_cancel', default_value='true'),
        DeclareLaunchArgument('ec_source', default_value='ec_source'),
        DeclareLaunchArgument('ec_sink', default_value='ec_sink'),
        DeclareLaunchArgument('use_google_asr', default_value='true'),
        DeclareLaunchArgument('google_credentials',
                              default_value='/root/google_service_account.json'),
        DeclareLaunchArgument('openai_key_file',
                              default_value='/root/openai_api.json'),
        DeclareLaunchArgument('google_voice', default_value='en-US-Neural2-F'),
        DeclareLaunchArgument('use_face', default_value='true'),
        DeclareLaunchArgument('thinking_behavior', default_value='true'),
        DeclareLaunchArgument('record_video', default_value='true'),
        DeclareLaunchArgument('gesture_behavior', default_value='true'),
        DeclareLaunchArgument('face_sim', default_value='true'),
        DeclareLaunchArgument('task_ui', default_value='true'),
        DeclareLaunchArgument('ui_db_url',
                              default_value='https://YOUR-PROJECT-default-rtdb.firebaseio.com'),
        DeclareLaunchArgument('ui_namespace', default_value='ella_ui'),
        DeclareLaunchArgument('robot_time_aware', default_value='false'),
        DeclareLaunchArgument('conversation_clock', default_value='true'),
        DeclareLaunchArgument('ui_google_sa',
                              default_value='/root/firebase_service_account.json'),
        DeclareLaunchArgument('reply_temperature', default_value='0.7'),
    ]

    use_ec = LaunchConfiguration('use_echo_cancel')
    condition = LaunchConfiguration('condition')

    effective_alsa_card = PythonExpression([
        "'-1' if '", use_ec, "'.lower() in ('true','1','yes') else '",
        LaunchConfiguration('alsa_card'), "'"])

    ec_env = [
        SetEnvironmentVariable('GOOGLE_APPLICATION_CREDENTIALS',
                               LaunchConfiguration('google_credentials')),
        SetEnvironmentVariable('PULSE_SOURCE', LaunchConfiguration('ec_source'),
                               condition=IfCondition(use_ec)),
        SetEnvironmentVariable('PULSE_SINK', LaunchConfiguration('ec_sink'),
                               condition=IfCondition(use_ec)),
        ExecuteProcess(
            cmd=['bash', '-c',
                 'warned=0; while true; do '
                 'if pactl list sinks short 2>/dev/null | '
                 'grep -q "[[:space:]]ec_sink[[:space:]]"; then '
                 'warned=0; '
                 'd=$(pactl get-default-sink 2>/dev/null); '
                 'if [ -n "$d" ] && [ "$d" != "ec_sink" ]; then '
                 'pactl set-default-sink ec_sink && '
                 'echo "[ec-guard] reclaimed default sink from $d"; fi; '
                 's=$(pactl get-default-source 2>/dev/null); '
                 'if [ -n "$s" ] && [ "$s" != "ec_source" ]; then '
                 'pactl set-default-source ec_source && '
                 'echo "[ec-guard] reclaimed default source from $s"; fi; '
                 'elif [ "$warned" = "0" ]; then '
                 'echo "[ec-guard] WARNING: ec_sink not loaded — echo '
                 'cancellation is OFF (PipeWire restart drops the module). '
                 'Run setup_echo_cancel.sh (commands.txt); it will be '
                 'adopted automatically."; warned=1; fi; '
                 'sleep 2; done'],
            name='ec_guard', output='screen',
            condition=IfCondition(use_ec)),
    ]

    return LaunchDescription(args + ec_env + [
        ExecuteProcess(cmd=['python3',
            '/root/m_ws/src/video_processing/scripts/finalize_sessions.py'],
            output='screen'),

        Node(package='audio_processing', executable='mic_streamer',
             name='mic_streamer', output='screen'),
        Node(package='audio_processing', executable='silero_vad',
             name='silero_vad', output='screen',
             parameters=[{'streaming_mode': LaunchConfiguration('streaming_vad'),
                          'hangover_s': LaunchConfiguration('vad_hangover_s')}]),
        Node(package='audio_processing', executable='turn_end_detector',
             name='turn_end_detector', output='screen', prefix='nice -n 10',
             parameters=[{'model_path': LaunchConfiguration('smart_turn_model')}]),
        Node(package='audio_processing', executable='google_asr',
             name='google_streaming_asr', output='screen',
             parameters=[{'pre_buffer_s': LaunchConfiguration('asr_pre_buffer_s')}],
             condition=IfCondition(LaunchConfiguration('use_google_asr'))),

        Node(package='conversation_runtime', executable='audio_sink',
             name='audio_sink', output='screen',
             parameters=[{'null_sink': LaunchConfiguration('null_sink'),
                          'alsa_card': effective_alsa_card,
                          'prebuffer_ms': 200.0}]),

        Node(package='pace_matching', executable='speech_synth',
             name='speech_synth', output='screen',
             parameters=[{
                 'tts_backend': 'google',
                 'speaking_rate': 1.0,
                 'google_voice': LaunchConfiguration('google_voice'),
             }]),
        Node(package='pace_matching', executable='user_state_tracker',
             name='user_state_tracker', output='screen'),
        Node(package='pace_matching', executable='pace_adapter',
             name='pace_adapter', output='screen',
             parameters=[{'condition': condition}]),

        Node(package='pace_matching', executable='dialog_manager',
             name='dialog_manager', output='screen',
             parameters=[{
                 'condition': condition,
                 'api_key_file': LaunchConfiguration('openai_key_file'),
                 'task_name': LaunchConfiguration('task_name'),
                 'response_model': LaunchConfiguration('response_model'),
                 'turn_silence_s': LaunchConfiguration('turn_silence_s'),
                 'incomplete_extend_s': LaunchConfiguration('incomplete_extend_s'),
                 'verdict_hold_budget_s': LaunchConfiguration('verdict_hold_budget_s'),
                 'allow_human_barge_in': LaunchConfiguration('allow_human_barge_in'),
                 'thinking_behavior': LaunchConfiguration('thinking_behavior'),
                 'record_video': LaunchConfiguration('record_video'),
                 'gesture_behavior': LaunchConfiguration('gesture_behavior'),
                 'echo_ngram_filter': LaunchConfiguration('echo_ngram_filter'),
                 'reply_temperature': LaunchConfiguration('reply_temperature'),
                 'conversation_clock': LaunchConfiguration('conversation_clock'),
             }]),

        Node(package='pace_matching', executable='task_ui',
             name='task_ui', output='screen',
             parameters=[{
                 'task_name': PythonExpression(
                     ["'", LaunchConfiguration('task_name'),
                      "' or 'practice'"]),
                 'db_url': LaunchConfiguration('ui_db_url'),
                 'namespace': LaunchConfiguration('ui_namespace'),
                 'google_sa': LaunchConfiguration('ui_google_sa'),
                 'api_key_file': LaunchConfiguration('openai_key_file'),
                 'robot_time_aware': LaunchConfiguration('robot_time_aware'),
             }],
             condition=IfCondition(LaunchConfiguration('task_ui'))),

        Node(package='motor_control', executable='motor_controller',
             name='motor_controller', output='screen',
             condition=IfCondition(LaunchConfiguration('gesture_behavior'))),

        Node(package='video_processing', executable='camera_streamer',
             name='camera_streamer', output='screen',
             condition=IfCondition(LaunchConfiguration('record_video'))),
        Node(package='video_processing', executable='video_saver',
             name='video_saver', output='screen',
             condition=IfCondition(LaunchConfiguration('record_video'))),

        Node(package='m_commons', executable='face_controller',
             name='face_controller', output='screen',
             parameters=[{'sim': LaunchConfiguration('face_sim')}],
             condition=IfCondition(LaunchConfiguration('use_face'))),

        ExecuteProcess(
            cmd=['node', '/root/face-server/server.js'], output='screen',
            condition=IfCondition(PythonExpression(
                ["'", LaunchConfiguration('use_face'),
                 "'.lower() in ('true','1','yes') and '",
                 LaunchConfiguration('face_sim'),
                 "'.lower() not in ('true','1','yes')"]))),
    ])

import 'package:camera/camera.dart';
import 'package:flutter/material.dart';
import 'package:bts_app/result_screen.dart';

class VideoRecordScreen extends StatefulWidget {
  const VideoRecordScreen({super.key, required this.camera});

  final CameraDescription camera;

  @override
  State<VideoRecordScreen> createState() => _VideoRecordScreenState();
}

class _VideoRecordScreenState extends State<VideoRecordScreen> {
  CameraController? _controller;
  bool _isRecording = false;
  bool _isInitializing = true;
  String? _errorMessage;

  @override
  void initState() {
    super.initState();
    _initCamera();
  }

  Future<void> _initCamera() async {
    try {
      final controller = CameraController(
        widget.camera,
        ResolutionPreset.high,
        enableAudio: true,
      );

      _controller = controller;

      await controller.initialize();

      if (!mounted) return;

      setState(() {
        _isInitializing = false;
        _errorMessage = null;
      });
    } catch (e) {
      debugPrint('카메라 초기화 오류: $e');
      if (!mounted) return;
      setState(() {
        _isInitializing = false;
        _errorMessage = '카메라를 초기화할 수 없습니다.\n($e)';
      });
    }
  }

  Future<void> _stopRecordingAndExit() async {
    try {
      if (_controller != null && _isRecording) {
        final file = await _controller!.stopVideoRecording();
        debugPrint('녹화된 파일 경로: ${file.path}');
      }
    } catch (e) {
      debugPrint('녹화 중지 오류: $e');
    } finally {
      setState(() {
        _isRecording = false;
      });
      if (mounted) {
        Navigator.of(context).pushReplacement(
          MaterialPageRoute(
            builder: (context) => const ResultScreen(),
          ),
        );
      }
    }
  }

  Future<void> _toggleRecording() async {
    // 카메라가 준비 안 됐으면 무시
    if (_controller == null || !_controller!.value.isInitialized) return;

    if (_isRecording) {
      await _stopRecordingAndExit();
    } else {
      try {
        await _controller!.startVideoRecording();
        if (!mounted) return;
        setState(() {
          _isRecording = true;
        });
      } catch (e) {
        debugPrint('녹화 시작 오류: $e');
      }
    }
  }

  @override
  void dispose() {
    _controller?.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      backgroundColor: Colors.black,
      extendBodyBehindAppBar: true,
      appBar: AppBar(
        title: const Text(
          '촬영 중',
          style: TextStyle(
            color: Colors.white,
            fontSize: 24,
            fontWeight: FontWeight.bold,
          ),
        ),
        centerTitle: true,
        backgroundColor: Colors.transparent,
        elevation: 0,
        iconTheme: const IconThemeData(color: Colors.white),
      ),
      body: _buildBody(),
    );
  }

  Widget _buildBody() {
    if (_isInitializing) {
      return const Center(
        child: CircularProgressIndicator(),
      );
    }

    if (_errorMessage != null) {
      return Center(
        child: Text(
          _errorMessage!,
          style: const TextStyle(color: Colors.white),
          textAlign: TextAlign.center,
        ),
      );
    }

    if (_controller == null || !_controller!.value.isInitialized) {
      return const Center(
        child: Text(
          '카메라가 준비되지 않았습니다.',
          style: TextStyle(color: Colors.white),
        ),
      );
    }

    // 실제 카메라 프리뷰 + 하단 버튼을 한 화면에서 겹쳐서 보여준다.
    return Stack(
      fit: StackFit.expand,
      children: [
        // 카메라 프리뷰
        Center(
          child: AspectRatio(
            aspectRatio: 9 / 16,
            child: CameraPreview(_controller!),
          ),
        ),
        // 하단 촬영 버튼
        SafeArea(
          child: Align(
            alignment: Alignment.bottomCenter,
            child: Padding(
              padding: const EdgeInsets.only(bottom: 24.0),
              child: SizedBox(
                width: 180,
                height: 56,
                child: ElevatedButton(
                  onPressed:
                      _controller != null && _controller!.value.isInitialized
                          ? _toggleRecording
                          : null,
                  style: ElevatedButton.styleFrom(
                    backgroundColor:
                        _isRecording ? Colors.redAccent : Colors.green,
                    shape: RoundedRectangleBorder(
                      borderRadius: BorderRadius.circular(8),
                    ),
                  ),
                  child: Text(
                    _isRecording ? '촬영 마침' : '촬영 시작',
                    style: const TextStyle(
                      fontSize: 20,
                      fontWeight: FontWeight.bold,
                      color: Colors.white,
                    ),
                  ),
                ),
              ),
            ),
          ),
        ),
      ],
    );
  }
}

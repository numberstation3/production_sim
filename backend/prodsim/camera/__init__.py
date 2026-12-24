"""Virtual cameras: pictures of the scene for image processing, over HTTP and RTSP.

They run in an own process (python -m prodsim.camera), which logs in at the simulator like
one more browser. So computing pictures never disturbs the cycle of the simulation.
"""

import cv2
import numpy as np

class StaffFilter:
    def __init__(self, uniform_color_hsv_lower=np.array([100, 50, 50]), 
                 uniform_color_hsv_upper=np.array([130, 255, 255])):
        # Default: Blue uniform
        self.lower = uniform_color_hsv_lower
        self.upper = uniform_color_hsv_upper

    def is_staff(self, frame, bbox) -> bool:
        """
        Determines if the person in the bounding box is a staff member.
        Extracts the upper torso and checks for the uniform color.
        """
        x1, y1, x2, y2 = [int(v) for v in bbox]
        
        # Ensure bbox is within frame boundaries
        h, w = frame.shape[:2]
        x1, y1 = max(0, x1), max(0, y1)
        x2, y2 = min(w, x2), min(h, y2)
        
        if x2 <= x1 or y2 <= y1:
            return False

        # Extract upper torso (top half of the bounding box)
        torso_y2 = y1 + (y2 - y1) // 2
        torso_roi = frame[y1:torso_y2, x1:x2]

        if torso_roi.size == 0:
            return False

        # Convert to HSV and create a mask for the uniform color
        hsv_roi = cv2.cvtColor(torso_roi, cv2.COLOR_BGR2HSV)
        mask = cv2.inRange(hsv_roi, self.lower, self.upper)

        # Calculate the percentage of the torso area that matches the uniform color
        match_ratio = cv2.countNonZero(mask) / (torso_roi.shape[0] * torso_roi.shape[1])
        
        # If more than 20% of the upper torso matches the uniform color, consider it staff
        return match_ratio > 0.20

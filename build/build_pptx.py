"""Build the .pptx deck."""
import sys, os
sys.path.insert(0, os.path.dirname(__file__))
os.chdir(os.path.join(os.path.dirname(__file__), ".."))

from pptx import Presentation
from pptx.util import Inches
from theme import W, H
from slides2 import BUILDERS  # noqa

OUT = "Linux-Based Intelligent Waste Sorting Robot.pptx"


def main():
    prs = Presentation()
    prs.slide_width = Inches(W)
    prs.slide_height = Inches(H)
    for i, fn in enumerate(BUILDERS):
        s = fn(prs)
        # speaker notes: short, classroom friendly
        notes = NOTES.get(i + 1, "")
        if notes:
            s.notes_slide.notes_text_frame.text = notes
    prs.core_properties.title = "Linux-Based Intelligent Waste Sorting Robot"
    prs.core_properties.subject = "Professional English presentation"
    prs.core_properties.author = ""
    prs.core_properties.keywords = "waste sorting, robotics, Linux, automation"
    prs.save(OUT)
    print("saved", OUT, os.path.getsize(OUT) / 1e6, "MB")


NOTES = {
 1: "Good morning everyone. Today I will talk about a Linux-based intelligent waste sorting robot.",
 2: "The presentation has four parts: introduction, structure, technology and summary.",
 3: "Section one is the introduction.",
 4: "The robot does three things. It sees the waste with a camera, it thinks with a Linux computer, "
    "and it acts with a robotic arm. One item takes about two seconds, and the machine can work all day.",
 5: "The machine has six main parts: camera, conveyor belt, Linux controller, robotic arm, sensors "
    "and collection bins.",
 6: "The robotic arm has six joints. Each joint has a motor and an angle sensor. It can reach the belt "
    "and all four bins, and it carries about three kilograms.",
 7: "The camera is the eye of the robot. It is fixed above the belt and takes about thirty pictures "
    "every second. All pictures go to the Linux computer.",
 8: "Section two explains the technology.",
 9: "How does the arm know where to go? First, vision gives one target point. Second, the controller "
    "calculates the shoulder, elbow and wrist angles. This is called inverse kinematics. Third, the "
    "motors turn to these angles and the gripper arrives above the bottle.",
 10: "For recognition, the camera sends a picture. The computer finds the shape, colour and size, and an "
     "AI model chooses the waste class: paper, plastic, metal or glass. The result goes to the controller.",
 11: "For grasping, sensors give the exact position. The fingers open wider than the object, then close. "
     "A force sensor stops at the right pressure, so soft waste is not crushed.",
 12: "Section three, the summary.",
 13: "In summary, this robot solves four problems: less manual labour, higher efficiency, fewer human "
     "errors and better recycling.",
 14: "Thank you for listening. I am happy to answer your questions.",
}

if __name__ == "__main__":
    main()

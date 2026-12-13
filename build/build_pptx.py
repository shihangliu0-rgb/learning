"""Build the .pptx deck."""
import sys, os
sys.path.insert(0, os.path.dirname(__file__))
os.chdir(os.path.join(os.path.dirname(__file__), ".."))

from pptx import Presentation
from pptx.util import Inches
from theme import W, H
from slides import BUILDERS, set_alpha_ring  # noqa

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
 1: "Good morning everyone. Today I will introduce a Linux-based intelligent waste sorting robot. "
    "It is an automated solution for waste classification.",
 2: "Why do we need it? Waste is increasing every day. Manual sorting is slow, dirty and sometimes "
    "dangerous. This robot protects the environment, sorts waste by type, reduces manual labour "
    "and improves sorting efficiency.",
 3: "The machine has six main parts: a camera, a conveyor belt, a Linux controller, a robotic arm, "
    "sensors and collection bins. The Linux controller is the centre of the system.",
 4: "This is how it works. Waste is placed on the belt. The camera takes an image. "
    "The vision system identifies the waste type. The Linux controller plans the movement. "
    "The robotic arm picks up the item and puts it into the correct bin. One cycle takes about two seconds.",
 5: "Linux is the operating system of the robot. It controls the hardware, processes sensor data, "
    "coordinates the components, supports image recognition and manages the whole operation. "
    "It is open source, stable and flexible.",
 6: "The robot can be used in recycling centres, smart cities, public waste collection and "
    "industrial waste management. It saves labour, improves efficiency, reduces errors and "
    "supports environmental protection.",
 7: "There are still challenges: recognition is difficult, waste has many shapes and sizes, "
    "accuracy and maintenance cost are issues. In the future we will see smarter AI, faster sorting, "
    "better robot control and smarter waste management systems.",
 8: "To conclude: the camera, the belt and the robotic arm form one automatic sorting cell, "
    "and Linux is the centre that connects everything. This machine makes waste sorting faster, "
    "safer and greener. Thank you for listening!",
}

if __name__ == "__main__":
    main()


class FaceController {
  constructor(elements = {}) {
    Object.assign(this, elements);
  }

  animateProperty(target, property, value, duration = 1000) {
    anime({
      targets: target,
      [property]: value,
      duration: duration,
      easing: "easeInOutQuad",
    });
  }

  blink(duration = 150) {
    this.animateProperty(
      [this.leftEye, this.rightEye],
      "scaleY",
      [1, 0, 1],
      duration
    );
  }

  startBlinking() {
    this.blinkingTimeline = anime.timeline({
      easing: "easeInOutQuad",
      loop: true,
      duration: 1800,
    });

    this.blinkingTimeline.add(
      {
        targets: [this.leftEye, this.rightEye],
        scaleY: [1, 0, 1],
        duration: 500,
      },
      1700
    );
  }

  stopBlinking() {
    if (this.blinkingTimeline) {
      this.blinkingTimeline.pause();
      this.blinkingTimeline = null;
      anime({
        targets: [this.leftEye, this.rightEye],
        scaleY: 1,
        duration: 500,
        easing: "easeOutQuad",
      });
    }
  }

  resetToOriginalState() {
    this.stopTalking();
    this.stopBlinking();
    this.stopBreathing();

    const timeline = anime.timeline({
      easing: "easeOutQuad",
      duration: 500,
    });

    timeline
      .add({
        targets: [this.leftEye, this.rightEye],
        backgroundColor: "#000000",
        scaleX: 1,
        scaleY: 1,
        skewX: 0,
        skewY: 0,
        skew: 0,
        scale: 1,
        translateX: "0%",
        translateY: "0%",
        borderRadius: "50%",
        duration: 500,
        easing: "easeOutQuad",
      }, 0)
      .add(
        {
          targets: [
            this.upperLeftEyelid,
            this.upperRightEyelid,
            this.lowerRightEyelid,
            this.lowerLeftEyelid,
          ],
          translateY: "0%",
          rotate: "0deg",
          duration: 500,
          easing: "easeInOutSine",
        },
        0
      )
      .add({
        targets: this.mouth,
        backgroundColor: "#ffc0cb",
        scaleX: 1,
        scaleY: 1,
        scale: 1,
        width: "20vmin",
        height: "8vmin",
        translateX: "0%",
        translateY: "0%",
        borderRadius: ["50% 50% 50% 50%", "0% 0% 70% 70%"],
        rotate: "0deg",
        duration: 500,
        easing: "easeOutQuad",
      }, 0)
      .add(
        {
          targets: [
            this.face,
            this.lowerLeftEyelid,
            this.lowerRightEyelid,
            this.upperLeftEyelid,
            this.upperRightEyelid,
          ],
          backgroundColor: "#f5f5f5",
        },
        0
      );
  }

  expressListening() {
    const timeline = anime.timeline({
      easing: "easeOutQuad",
      duration: 500,
    });

    timeline
      .add({
        targets: [this.leftEye, this.rightEye],
        scaleX: 1.1,
        scaleY: 1.1,
        duration: 500,
        easing: "easeOutQuad",
      })
      .add(
        {
          targets: [this.lowerLeftEyelid, this.lowerRightEyelid],
          translateY: "-10%",
          duration: 500,
          easing: "easeInOutSine",
        },
        0
      )
      .add({
        targets: this.mouth,
        borderRadius: "50% 50% 50% 50%",
        translateY: "0%",
        scaleX: 1.05,
        scaleY: 1,
        duration: 500,
        easing: "easeOutQuad",
      });
  }

  startTalking() {
    if (this.talkingTimeline) return;
    this.talkingTimeline = anime.timeline({
      easing: "easeInOutQuad",
      loop: true,
      duration: 200,
    });

    this.talkingTimeline
      .add({
        targets: this.mouth,
        scaleY: [1, 1.2],
        scaleX: [1, 1.1],
        duration: 200,
        easing: "easeInOutSine",
      })
      .add({
        targets: this.mouth,
        scaleY: 1,
        scaleX: 1,
        duration: 200,
        easing: "easeInOutSine",
      })
      .add({
        targets: this.mouth,
        scaleY: [1, 1.3],
        scaleX: [1, 1.15],
        duration: 300,
        easing: "easeInOutSine",
      })
      .add({
        targets: this.mouth,
        scaleY: 1,
        scaleX: 1,
        duration: 300,
        easing: "easeInOutSine",
      });
  }

  stopTalking() {
    if (this.talkingTimeline) {
      this.talkingTimeline.pause();
      this.talkingTimeline = null;

      anime({
        targets: this.mouth,
        scaleY: 1,
        scaleX: 1,
        duration: 500,
        easing: "easeOutQuad",
      });
    }
  }

  startBreathing() {
    this.breathingTimeline = anime.timeline({
      easing: "easeInOutQuad",
      loop: true,
    });

    this.breathingTimeline
      .add({
        targets: [this.leftEye, this.rightEye],
        scaleY: [1, 0.9, 1],
        duration: 1000,
      })
      .add({
        targets: this.face,
        scale: [0.99, 1.01],
        duration: 1500,
      })
      .add({
        targets: this.face,
        scale: [1.01, 0.99],
        duration: 1500,
      });
  }

  stopBreathing() {
    if (this.breathingTimeline) {
      this.breathingTimeline.pause();
      this.breathingTimeline = null;

      anime({
        targets: [this.leftEye, this.rightEye],
        scaleY: 1,
        duration: 500,
        easing: "easeOutQuad",
      });

      anime({
        targets: this.face,
        scale: 1,
        duration: 500,
        easing: "easeOutQuad",
      });
    }
  }

  expressThinking() {
    const timeline = anime.timeline({
      easing: "easeInOutQuad",
      duration: 1000,
    });

    timeline
      .add(
        {
          targets: this.leftEye,
          scaleX: 1,
          scaleY: 1,
          borderRadius: "50%",
          translateX: "0%",
          translateY: "-10%",
        },
        0
      )
      .add(
        {
          targets: this.rightEye,
          scaleX: 1.2,
          scaleY: 1.2,
          borderRadius: "50%",
          translateX: "0%",
          translateY: "0%",
        },
        0
      )
      .add(
        {
          targets: this.upperRightEyelid,
          translateY: "10%",
          rotate: "-10deg",
        },
        0
      )
      .add(
        {
          targets: this.lowerRightEyelid,
          translateY: "-10%",
          rotate: "-10deg",
        },
        0
      )
      .add(
        {
          targets: this.mouth,
          backgroundColor: "#FFC0CB",
          scaleX: 1,
          scaleY: 1,
          borderRadius: "0%",
          translateX: "0%",
          translateY: "0%",
          width: "10vmin",
          height: "2vmin",
        },
        0
      );
  }

  expressHappy(intensity = "high") {
    const timeline = anime.timeline({
      easing: "easeInOutQuad",
      duration: 1000,
    });

    if (intensity === "low") {
      timeline
        .add({
          targets: [this.leftEye, this.rightEye],
          scaleX: 1.1,
          scaleY: 1.1,
          translateY: "-5%",
          backgroundColor: "#4FC3F7",
          duration: 1000,
        })
        .add(
          {
            targets: [this.upperLeftEyelid, this.upperRightEyelid],
            translateY: "-20%",
            rotate: "10deg",
            duration: 1000,
          },
          0
        )
        .add(
          {
            targets: [this.lowerLeftEyelid, this.lowerRightEyelid],
            translateY: "-10%",
            duration: 1000,
          },
          0
        )
        .add({
          targets: this.mouth,
          scaleX: 1.5,
          scaleY: 1.2,
          duration: 1000,
        }, 0);
    } else {
      timeline
        .add({
          targets: [this.leftEye, this.rightEye],
          scaleX: 1.2,
          scaleY: 1.2,
          backgroundColor: "#4FC3F7",
          duration: 1000,
        })
        .add(
          {
            targets: [this.upperLeftEyelid, this.upperRightEyelid],
            translateY: "-50%",
            duration: 1000,
          },
          0
        )
        .add(
          {
            targets: [this.lowerLeftEyelid],
            translateY: "-50%",
            rotate: "15deg",
            duration: 1000,
          },
          0
        )
        .add(
          {
            targets: [this.lowerRightEyelid],
            translateY: "-50%",
            rotate: "-15deg",
            duration: 1000,
          },
          0
        )
        .add({
          targets: this.mouth,
          scaleX: 1.2,
          scaleY: 1.1,
          backgroundColor: "#FFB6C1",
          duration: 1000,
        }, 0);
    }
  }

  expressSad(intensity = "low") {
    const timeline = anime.timeline({
      easing: "easeInOutQuad",
      duration: 1000,
    });

    if (intensity === "low") {
      timeline
        .add({
          targets: [this.leftEye, this.rightEye],
          scaleX: 0.9,
          scaleY: 0.9,
          translateY: "5%",
          backgroundColor: "#6A8EAE",
          duration: 1000,
        })
        .add(
          {
            targets: [this.upperLeftEyelid],
            translateY: "20%",
            rotate: "-10deg",
            duration: 1000,
          },
          0
        )
        .add(
          {
            targets: [this.upperRightEyelid],
            translateY: "20%",
            rotate: "10deg",
            duration: 1000,
          },
          0
        )
        .add({
          targets: this.mouth,
          scaleX: 0.9,
          scaleY: 0.7,
          borderRadius: "50% 50% 0% 0%",
          backgroundColor: "#A9B0B3",
          duration: 1000,
        }, 0);
    } else {
      timeline
        .add({
          targets: [this.leftEye, this.rightEye],
          scaleX: 0.6,
          scaleY: 0.6,
          translateY: "10%",
          backgroundColor: "#1E3A5F",
          duration: 1000,
        })
        .add(
          {
            targets: [this.upperLeftEyelid],
            translateY: "40%",
            rotate: "-15deg",
            duration: 1000,
          },
          0
        )
        .add(
          {
            targets: [this.upperRightEyelid],
            translateY: "40%",
            rotate: "15deg",
            duration: 1000,
          },
          0
        )
        .add({
          targets: this.mouth,
          scaleX: 0.8,
          scaleY: 0.5,
          borderRadius: "0%",
          backgroundColor: "#708090",
          duration: 1000,
        }, 0);
    }
  }

  expressAngry(intensity = "low") {
    const timeline = anime.timeline({
      easing: "easeInOutQuad",
      duration: 1000,
    });

    if (intensity === "high") {
      timeline
        .add({
          targets: [this.leftEye, this.rightEye],
          scaleX: 1.1,
          scaleY: 1.1,
          translateX: "-5%",
          backgroundColor: "#FF0000",
          duration: 1000,
        })
        .add(
          {
            targets: [this.upperLeftEyelid],
            translateY: "35%",
            rotate: "20deg",
            duration: 1000,
          },
          0
        )
        .add(
          {
            targets: [this.upperRightEyelid],
            translateY: "35%",
            rotate: "-20deg",
            duration: 1000,
          },
          0
        )
        .add(
          {
            targets: [this.lowerLeftEyelid, this.lowerRightEyelid],
            translateY: "10%",
            rotate: "10deg",
            duration: 1000,
          },
          0
        )
        .add({
          targets: this.mouth,
          scaleX: 1.2,
          scaleY: 0.8,
          borderRadius: "0%",
          backgroundColor: "#B22222",
          duration: 1000,
        }, 0);
    } else {
      timeline
        .add({
          targets: [this.leftEye, this.rightEye],
          scaleX: 0.9,
          scaleY: 0.9,
          translateX: "-2%",
          backgroundColor: "#FF4500",
          duration: 1000,
        })
        .add(
          {
            targets: [this.upperLeftEyelid],
            translateY: "20%",
            rotate: "10deg",
            duration: 1000,
          },
          0
        )
        .add(
          {
            targets: [this.upperRightEyelid],
            translateY: "20%",
            rotate: "-10deg",
            duration: 1000,
          },
          0
        )
        .add(
          {
            targets: [this.lowerLeftEyelid, this.lowerRightEyelid],
            translateY: "5%",
            duration: 1000,
          },
          0
        )
        .add({
          targets: this.mouth,
          scaleX: 1.1,
          scaleY: 0.9,
          borderRadius: "50% 50% 0% 0%",
          backgroundColor: "#CD5C5C",
          duration: 1000,
        }, 0);
    }
  }

  expressSurprised(intensity = "low") {
    const timeline = anime.timeline({
      easing: "easeInOutQuad",
      duration: 1000,
    });

    if (intensity === "low") {
      timeline
        .add({
          targets: [this.leftEye, this.rightEye],
          scaleX: 1.2,
          scaleY: 1.2,
          translateY: "-10%",
          backgroundColor: "#B0C4DE",
          duration: 1000,
        })
        .add(
          {
            targets: [this.upperLeftEyelid, this.upperRightEyelid],
            translateY: "-30%",
            rotate: "10deg",
            duration: 1000,
          },
          0
        )
        .add(
          {
            targets: [this.lowerLeftEyelid, this.lowerRightEyelid],
            translateY: "10%",
            duration: 1000,
          },
          0
        )
        .add({
          targets: this.mouth,
          width: "15vmin",
          height: "15vmin",
          borderRadius: "100%",
          backgroundColor: "#D3D3D3",
          duration: 1000,
        }, 0);
    } else {
      timeline
        .add({
          targets: [this.leftEye, this.rightEye],
          scaleX: 1.5,
          scaleY: 1.5,
          backgroundColor: "#87CEEB",
          duration: 1000,
        })
        .add(
          {
            targets: [this.upperLeftEyelid, this.upperRightEyelid],
            translateY: "-50%",
            duration: 1000,
          },
          0
        )
        .add(
          {
            targets: [this.lowerLeftEyelid],
            translateY: "50%",
            rotate: "15deg",
            duration: 1000,
          },
          0
        )
        .add(
          {
            targets: [this.lowerRightEyelid],
            translateY: "50%",
            rotate: "-15deg",
            duration: 1000,
          },
          0
        )
        .add({
          targets: this.mouth,
          width: "20vmin",
          height: "20vmin",
          borderRadius: "100%",
          backgroundColor: "#4682B4",
          duration: 1000,
        }, 0);
    }
  }

  expressStressed(intensity = "low") {
    const timeline = anime.timeline({
      easing: "easeInOutQuad",
      duration: 1000,
    });

    if (intensity === "low") {
      timeline
        .add({
          targets: [this.leftEye, this.rightEye],
          scaleX: 1.2,
          scaleY: 0.8,
          translateY: "-3%",
          backgroundColor: "rgba(226, 133, 41, 1)",
          borderRadius: "0%",
          duration: 1000,
        })
        .add(
          {
            targets: [this.upperLeftEyelid],
            translateY: "20%",
            rotate: "5deg",
            duration: 1000,
          },
          0
        )
        .add(
          {
            targets: [this.upperRightEyelid],
            translateY: "20%",
            rotate: "-5deg",
            duration: 1000,
          },
          0
        )
        .add(
          {
            targets: [this.lowerLeftEyelid, this.lowerRightEyelid],
            rotate: "5deg",
            duration: 1000,
          },
          0
        )
        .add({
          targets: this.mouth,
          scaleX: 1.2,
          scaleY: 0.9,
          borderRadius: "0",
          backgroundColor: "#CD5C5C",
          duration: 1000,
        }, 0);
    } else {
      timeline
        .add({
          targets: [this.leftEye, this.rightEye],
          scaleX: 1.2,
          scaleY: 1.2,
          translateY: "-5%",
          backgroundColor: "#FFA500",
          borderRadius: "30%",
          duration: 1000,
        })
        .add(
          {
            targets: [this.upperLeftEyelid],
            translateY: "40%",
            rotate: "5deg",
            duration: 1000,
          },
          0
        )
        .add(
          {
            targets: [this.upperRightEyelid],
            translateY: "40%",
            rotate: "-5deg",
            duration: 1000,
          },
          0
        )
        .add(
          {
            targets: [this.lowerLeftEyelid, this.lowerRightEyelid],
            translateY: "-10%",
            duration: 1000,
          },
          0
        )
        .add({
          targets: this.mouth,
          scaleX: 1.2,
          scaleY: 0.8,
          borderRadius: "20%",
          backgroundColor: "#8B0000",
          duration: 1000,
        }, 0);
    }
  }

  expressCalm(intensity = "high") {
    const timeline = anime.timeline({
      easing: "easeInOutQuad",
      duration: 1000,
    });

    if (intensity === "low") {
      timeline
        .add({
          targets: [this.leftEye, this.rightEye],
          scaleX: 1.0,
          scaleY: 1.0,
          backgroundColor: "rgba(141, 240, 130, 1)",
          borderRadius: "50%",
          duration: 1000,
        })
        .add(
          {
            targets: [this.lowerLeftEyelid, this.lowerRightEyelid],
            translateY: "-15%",
            duration: 1000,
          },
          0
        )
        .add({
          targets: this.mouth,
          scaleX: 0.8,
          scaleY: 0.8,
          duration: 1000,
        }, 0);
    } else {
      timeline
        .add({
          targets: [this.leftEye, this.rightEye],
          scaleX: 1.1,
          scaleY: 1.1,
          backgroundColor: "rgba(141, 240, 130, 1)",
          borderRadius: "50%",
          duration: 1000,
        })
        .add(
          {
            targets: [this.upperLeftEyelid],
            translateY: "10%",
            rotate: "-10deg",
            duration: 1000,
          },
          0
        )
        .add(
          {
            targets: [this.upperRightEyelid],
            translateY: "10%",
            rotate: "10deg",
            duration: 1000,
          },
          0
        )
        .add(
          {
            targets: [this.lowerLeftEyelid, this.lowerRightEyelid],
            translateY: "-20%",
            duration: 1000,
          },
          0
        )
    }
  }

  expressConfused(intensity = "high") {
    const timeline = anime.timeline({
      easing: "easeInOutQuad",
      duration: 1000,
    });

    if (intensity === "low") {
      timeline
        .add({
          targets: [this.leftEye],
          scaleX: 1.3,
          scaleY: 1.3,
          translateY: "-5%",
          borderRadius: "55%",
          duration: 1000,
        })
        .add({
          targets: [this.rightEye],
          scaleX: 0.8,
          scaleY: 0.8,
          translateY: "5%",
          borderRadius: "50%",
          duration: 1000,
        }, 0)
        .add({
          targets: [this.upperLeftEyelid],
          translateY: "10%",
          duration: 1000,
        }, 0)
        .add({
          targets: [this.upperRightEyelid],
          translateY: "10%",
          rotate: "5deg",
          duration: 1000,
        }, 0)
        .add({
          targets: [this.lowerLeftEyelid],
          translateY: "-15%",
          rotate: "-15deg",
          duration: 1000,
        }, 0)
        .add({
          targets: this.mouth,
          scaleX: 1.1,
          scaleY: 1.0,
          borderRadius: "50% 50% 50% 50%",
          backgroundColor: "#FFDAB9",
          duration: 1000,
        }, 0);
    } else {
      timeline
        .add({
          targets: [this.rightEye],
          scaleX: 1.3,
          scaleY: 1.3,
          translateY: "-5%",
          backgroundColor: "rgba(33, 1, 49, 1)",
          borderRadius: "60%",
          duration: 1000,
        })
        .add({
          targets: [this.leftEye],
          scaleX: 0.6,
          scaleY: 0.6,
          rotate: "-10deg",
          translateY: "5%",
          backgroundColor: "rgba(33, 1, 49, 1)",
          borderRadius: "0%",
          duration: 1000,
        }, 0)
        .add({
          targets: [this.upperRightEyelid],
          translateY: "10%",
          rotate: "15deg",
          duration: 1000,
        }, 0)
        .add({
          targets: [this.upperLeftEyelid],
          translateY: "10%",
          duration: 1000,
        }, 0)
        .add({
          targets: [this.lowerRightEyelid],
          translateY: "-10%",
          rotate: "15deg",
          duration: 1000,
        }, 0)
        .add({
          targets: [this.lowerLeftEyelid],
          translateY: "5%",
          duration: 1000,
        }, 0)
        .add({
          targets: this.mouth,
          scaleX: 1.2,
          scaleY: 1.0,
          borderRadius: "50% 50%",
          backgroundColor: "#F4A460",
          duration: 1000,
        }, 0);
    }
  }

  expressConcern(intensity = "high") {
    const timeline = anime.timeline({
      easing: "easeInOutQuad",
      duration: 1000,
    });

    if (intensity === "low") {
      timeline
        .add({
          targets: [this.leftEye, this.rightEye],
          scaleX: 1.0,
          scaleY: 0.9,
          translateY: "2%",
          backgroundColor: "#F5DEB3",
          duration: 1000,
        })
        .add(
          {
            targets: [this.upperLeftEyelid],
            translateY: "15%",
            rotate: "-5deg",
            duration: 1000,
          },
          0
        )
        .add(
          {
            targets: [this.upperRightEyelid],
            translateY: "15%",
            rotate: "5deg",
            duration: 1000,
          },
          0
        )
        .add({
          targets: this.mouth,
          scaleX: 0.9,
          scaleY: 0.8,
          borderRadius: "50% 50% 0% 0%",
          backgroundColor: "#D2B48C",
          duration: 1000,
        }, 0);
    } else {
      timeline
        .add({
          targets: [this.leftEye, this.rightEye],
          scaleX: 0.9,
          scaleY: 0.8,
          translateY: "5%",
          backgroundColor: "#DEB887",
          duration: 1000,
        })
        .add(
          {
            targets: [this.upperLeftEyelid],
            translateY: "25%",
            rotate: "-10deg",
            duration: 1000,
          },
          0
        )
        .add(
          {
            targets: [this.upperRightEyelid],
            translateY: "25%",
            rotate: "10deg",
            duration: 1000,
          },
          0
        )
        .add({
          targets: this.mouth,
          scaleX: 0.8,
          scaleY: 0.7,
          borderRadius: "50% 50% 0% 0%",
          backgroundColor: "#A0522D",
          duration: 1000,
        }, 0);
    }
  }

  expressFear(intensity = "high") {
    const timeline = anime.timeline({
      easing: "easeInOutQuad",
      duration: 1000,
    });

    if (intensity === "low") {
      timeline
        .add({
          targets: [this.leftEye, this.rightEye],
          scaleX: 1.1,
          scaleY: 1.3,
          translateY: "-5%",
          backgroundColor: "#ADD8E6",
          duration: 1000,
        })
        .add(
          {
            targets: [this.upperLeftEyelid],
            translateY: "-10%",
            rotate: "5deg",
            duration: 1000,
          },
          0
        )
        .add(
          {
            targets: [this.upperRightEyelid],
            translateY: "-10%",
            rotate: "-5deg",
            duration: 1000,
          },
          0
        )
        .add(
          {
            targets: [this.lowerLeftEyelid],
            translateY: "10%",
            rotate: "-5deg",
            duration: 1000,
          },
          0
        )
        .add(
          {
            targets: [this.lowerRightEyelid],
            translateY: "10%",
            rotate: "5deg",
            duration: 1000,
          },
          0
        )
        .add({
          targets: this.mouth,
          scaleX: 1.2,
          scaleY: 0.8,
          borderRadius: "50% 50% 0% 0%",
          backgroundColor: "#F08080",
          duration: 1000,
        }, 0);
    } else {
      timeline
        .add({
          targets: [this.leftEye, this.rightEye],
          scaleX: 1.2,
          scaleY: 1.5,
          translateY: "-10%",
          backgroundColor: "#4682B4",
          duration: 1000,
        })
        .add(
          {
            targets: [this.upperLeftEyelid],
            translateY: "-20%",
            rotate: "10deg",
            duration: 1000,
          },
          0
        )
        .add(
          {
            targets: [this.upperRightEyelid],
            translateY: "-20%",
            rotate: "-10deg",
            duration: 1000,
          },
          0
        )
        .add(
          {
            targets: [this.lowerLeftEyelid],
            translateY: "20%",
            rotate: "-10deg",
            duration: 1000,
          },
          0
        )
        .add(
          {
            targets: [this.lowerRightEyelid],
            translateY: "20%",
            rotate: "10deg",
            duration: 1000,
          },
          0
        )
        .add({
          targets: this.mouth,
          scaleX: 1.5,
          scaleY: 0.5,
          borderRadius: "50% 50% 0% 0%",
          backgroundColor: "#B22222",
          duration: 1000,
        }, 0);
    }
  }

  expressDisgust(intensity = "low") {
    const timeline = anime.timeline({
      easing: "easeInOutQuad",
      duration: 1000,
    });

    if (intensity === "low") {
      timeline
        .add({
          targets: [this.leftEye],
          scaleX: 0.9,
          scaleY: 0.8,
          translateY: "5%",
          backgroundColor: "#9ACD32",
          duration: 1000,
        })
        .add({
          targets: [this.rightEye],
          scaleX: 0.8,
          scaleY: 0.7,
          translateY: "10%",
          backgroundColor: "#9ACD32",
          duration: 1000,
        }, 0)
        .add({
          targets: [this.upperLeftEyelid],
          translateY: "10%",
          rotate: "10deg",
          duration: 1000,
        }, 0)
        .add({
          targets: [this.upperRightEyelid],
          translateY: "15%",
          rotate: "-10deg",
          duration: 1000,
        }, 0)
        .add({
          targets: this.mouth,
          scaleX: 1.1,
          scaleY: 0.8,
          borderRadius: "50% 50% 0% 0%",
          backgroundColor: "#D2B48C",
          duration: 1000,
        }, 0);
    } else {
      timeline
        .add({
          targets: [this.leftEye],
          translateY: "10%",
          backgroundColor: "#556B2F",
          duration: 1000,
        })
        .add({
          targets: [this.rightEye],
          scaleX: 0.7,
          scaleY: 0.6,
          translateY: "15%",
          backgroundColor: "#556B2F",
          duration: 1000,
        }, 0)
        .add({
          targets: [this.upperLeftEyelid],
          translateY: "20%",
          rotate: "15deg",
          duration: 1000,
        }, 0)
        .add({
          targets: [this.upperRightEyelid],
          translateY: "25%",
          rotate: "-15deg",
          duration: 1000,
        }, 0)
        .add({
          targets: [this.lowerLeftEyelid],
          translateY: "-20%",
          rotate: "15deg",
          duration: 1000,
        }, 0)
        .add({
          targets: [this.lowerRightEyelid],
          translateY: "-25%",
          rotate: "-15deg",
          duration: 1000,
        }, 0)
        .add({
          targets: this.mouth,
          scaleX: 1.2,
          scaleY: 1.4,
          borderRadius: "50% 50% 0% 0%",
          backgroundColor: "#8B4513",
          duration: 1000,
        }, 0);
    }
  }

  expressShocked(intensity = "low") {
    const timeline = anime.timeline({
      easing: "easeInOutQuad",
      duration: 1000,
    });

    if (intensity === "low") {
      timeline
        .add({
          targets: [this.leftEye, this.rightEye],
          backgroundColor: "#87CEEB",
          scaleX: 1.2,
          scaleY: 1.2,
          duration: 1000,
        })
        .add(
          {
            targets: [this.upperLeftEyelid, this.upperRightEyelid],
            translateY: "25%",
            rotate: "0deg",
            duration: 1000,
          },
          0
        )
        .add(
          {
            targets: [this.lowerLeftEyelid],
            translateY: "-5%",
            rotate: "3deg",
            duration: 1000,
          },
          0
        )
        .add(
          {
            targets: [this.lowerRightEyelid],
            translateY: "-5%",
            rotate: "-3deg",
            duration: 1000,
          },
          0
        )
        .add({
          targets: this.mouth,
          backgroundColor: "#FFB6C1",
          width: "12vmin",
          height: "12vmin",
          borderRadius: "50%",
          translateX: "0%",
          translateY: "0%",
          rotate: "0deg",
          duration: 1000,
        }, 0);
    } else {
      timeline
        .add({
          targets: [this.leftEye, this.rightEye],
          backgroundColor: "#00BFFF",
          scaleX: 1.5,
          scaleY: 1.5,
          borderRadius: "50%",
          duration: 1000,
        })
        .add(
          {
            targets: [this.upperLeftEyelid, this.upperRightEyelid],
            translateY: "0%",
            rotate: "0deg",
            duration: 1000,
          },
          0
        )
        .add(
          {
            targets: [this.lowerLeftEyelid],
            translateY: "-10%",
            rotate: "-5deg",
            duration: 1000,
          },
          0
        )
        .add(
          {
            targets: [this.lowerRightEyelid],
            translateY: "-10%",
            rotate: "5deg",
            duration: 1000,
          },
          0
        )
        .add({
          targets: this.mouth,
          backgroundColor: "#FFC0CB",
          scaleX: 2,
          scaleY: 1,
          borderRadius: "50% 50% 0% 0%",
          translateX: "0%",
          translateY: "0%",
          rotate: "0deg",
          duration: 1000,
        }, 0);
    }
  }

  expressTired(intensity = "low") {
    const timeline = anime.timeline({
      easing: "easeInOutQuad",
      duration: 1000,
    });

    if (intensity === "low") {
      timeline
        .add({
          targets: [this.leftEye, this.rightEye],
          backgroundColor: "#D3D3D3",
          scaleX: 0.9,
          scaleY: 0.9,
          borderRadius: "25%",
          duration: 1000,
        })
        .add(
          {
            targets: [this.upperLeftEyelid],
            translateY: "35%",
            rotate: "-10deg",
            duration: 1000,
          },
          0
        )
        .add(
          {
            targets: [this.upperRightEyelid],
            translateY: "35%",
            rotate: "10deg",
            duration: 1000,
          },
          0
        )
        .add(
          {
            targets: [this.lowerLeftEyelid, this.lowerRightEyelid],
            translateY: "-5%",
            duration: 1000,
          },
          0
        )
        .add({
          targets: this.mouth,
          backgroundColor: "#FFC0CB",
          scaleX: 1,
          scaleY: 1,
          borderRadius: "50% 50% 0% 0%",
          width: "10vmin",
          height: "8vmin",
          duration: 1000,
        }, 0);
    } else {
      timeline
        .add({
          targets: [this.leftEye, this.rightEye],
          backgroundColor: "#808080",
          scaleX: 0.5,
          scaleY: 0.5,
          duration: 1000,
        })
        .add(
          {
            targets: [this.upperLeftEyelid],
            translateY: "25%",
            rotate: "10deg",
            duration: 1000,
          },
          0
        )
        .add(
          {
            targets: [this.upperRightEyelid],
            translateY: "25%",
            rotate: "-10deg",
            duration: 1000,
          },
          0
        )
        .add(
          {
            targets: [this.lowerLeftEyelid, this.lowerRightEyelid],
            translateY: "-25%",
            duration: 1000,
          },
          0
        )
        .add({
          targets: this.mouth,
          backgroundColor: "#D8BFD8",
          scaleX: 1.1,
          scaleY: 1,
          borderRadius: "50% 50% 0% 0%",
          width: "12vmin",
          height: "8vmin",
          duration: 1000,
        }, 0);
    }
  }

  expressInterested(intensity = "low") {
    const timeline = anime.timeline({
      easing: "easeInOutQuad",
      duration: 1000,
    });

    if (intensity === "low") {
      timeline
        .add({
          targets: this.leftEye,
          backgroundColor: "#000000",
          scaleX: 1.2,
          scaleY: 1.2,
          borderRadius: "30%",
          translateX: "0%",
          translateY: "0%",
          duration: 1000,
        })
        .add({
          targets: this.rightEye,
          backgroundColor: "#000000",
          scaleX: 1.2,
          scaleY: 1.2,
          borderRadius: "30%",
          translateX: "0%",
          translateY: "0%",
          duration: 1000,
        }, 0)
        .add({
          targets: [this.upperLeftEyelid, this.upperRightEyelid],
          translateY: "5%",
          rotate: "0deg",
          duration: 1000,
        }, 0)
        .add({
          targets: [this.lowerLeftEyelid, this.lowerRightEyelid],
          translateY: "-5%",
          rotate: "0deg",
          duration: 1000,
        }, 0)
        .add({
          targets: this.mouth,
          backgroundColor: "#FFB6C1",
          scaleX: 0.9,
          scaleY: 0.9,
          borderRadius: "0% 0% 50% 50%",
          translateX: "0%",
          translateY: "0%",
          duration: 1000,
        }, 0);
    } else {
      timeline
        .add({
          targets: [this.leftEye, this.rightEye],
          backgroundColor: "#000000",
          scaleX: 1.5,
          scaleY: 1.5,
          borderRadius: "0%",
          duration: 1000,
        })
        .add(
          {
            targets: [this.upperLeftEyelid, this.upperRightEyelid],
            translateY: "25%",
            duration: 1000,
          },
          0
        )
        .add(
          {
            targets: [this.lowerLeftEyelid, this.lowerRightEyelid],
            translateY: "-10%",
            duration: 1000,
          },
          0
        )
        .add({
          targets: this.mouth,
          backgroundColor: "#FF6347",
          scaleX: 1.2,
          scaleY: 1.2,
          width: "12vmin",
          height: "8vmin",
          borderRadius: "0% 0% 50% 50%",
          translateX: "0%",
          translateY: "0%",
          duration: 1000,
        }, 0);
    }
  }

  expressSorrow(intensity = "low") {
    const timeline = anime.timeline({
      easing: "easeInOutQuad",
      duration: 1000,
    });

    if (intensity === "low") {
      timeline
        .add({
          targets: [this.leftEye, this.rightEye],
          backgroundColor: "#B0C4DE",
          scaleX: 0.9,
          scaleY: 0.9,
          duration: 1000,
        })
        .add(
          {
            targets: [this.upperLeftEyelid, this.upperRightEyelid],
            translateY: "15%",
            duration: 1000,
          },
          0
        )
        .add(
          {
            targets: [this.lowerLeftEyelid, this.lowerRightEyelid],
            translateY: "-10%",
            duration: 1000,
          },
          0
        )
        .add({
          targets: this.mouth,
          backgroundColor: "#DDB6C1",
          width: "8vmin",
          height: "6vmin",
          borderRadius: "50% 50% 0% 0%",
          translateY: "5%",
          duration: 1000,
        }, 0);
    } else {
      timeline
        .add({
          targets: [this.leftEye, this.rightEye],
          backgroundColor: "#708090",
          scaleX: 0.5,
          scaleY: 0.5,
          duration: 1000,
        })
        .add(
          {
            targets: [this.upperLeftEyelid],
            translateY: "25%",
            rotate: "-15deg",
            duration: 1000,
          },
          0
        )
        .add(
          {
            targets: [this.upperRightEyelid],
            translateY: "25%",
            rotate: "15deg",
            duration: 1000,
          },
          0
        )
        .add(
          {
            targets: [this.lowerLeftEyelid],
            translateY: "-10%",
            rotate: "-5deg",
            duration: 1000,
          },
          0
        )
        .add(
          {
            targets: [this.lowerRightEyelid],
            translateY: "-10%",
            rotate: "5deg",
            duration: 1000,
          },
          0
        )
        .add({
          targets: this.mouth,
          backgroundColor: "#D3A3A3",
          width: "12vmin",
          height: "8vmin",
          borderRadius: "50% 50% 0% 0%",
          scaleX: 1.2,
          scaleY: 1,
          duration: 1000,
        }, 0);
    }
  }

  expressExcitement(intensity = "low") {
    const timeline = anime.timeline({
      easing: "easeInOutQuad",
      duration: 1000,
    });

    if (intensity === "low") {
      timeline
        .add({
          targets: this.leftEye,
          backgroundColor: "#ADD8E6",
          scaleX: 1.2,
          scaleY: 1.2,
          borderRadius: "20%",
          duration: 1000,
        })
        .add({
          targets: this.rightEye,
          backgroundColor: "#ADD8E6",
          scaleX: 1.2,
          scaleY: 1.2,
          borderRadius: "20%",
          duration: 1000,
        }, 0)
        .add({
          targets: [this.upperLeftEyelid, this.upperRightEyelid],
          translateY: "25%",
          duration: 1000,
        }, 0)
        .add({
          targets: [this.lowerLeftEyelid, this.lowerRightEyelid],
          translateY: "-10%",
          duration: 1000,
        }, 0)
        .add({
          targets: this.mouth,
          backgroundColor: "#FFC0CB",
          scaleX: 1.2,
          scaleY: 1.2,
          borderRadius: "0% 0% 50% 50%",
          duration: 1000,
        }, 0);
    } else {
      timeline
        .add({
          targets: [this.leftEye, this.rightEye],
          backgroundColor: "#40E0D0",
          scaleX: 2,
          scaleY: 2,
          borderRadius: "10%",
          translateY: "-10%",
          duration: 1000,
        })
        .add(
          {
            targets: [this.upperLeftEyelid, this.upperRightEyelid],
            translateY: "50%",
            duration: 1000,
          },
          0
        )
        .add(
          {
            targets: [this.lowerLeftEyelid, this.lowerRightEyelid],
            translateY: "-50%",
            duration: 1000,
          },
          0
        )
        .add({
          targets: this.mouth,
          backgroundColor: "#FF7F50",
          scaleX: 1.5,
          scaleY: 1,
          borderRadius: "0% 0% 50% 50%",
          width: "18vmin",
          duration: 1000,
        }, 0);
    }
  }

  expressAnger(intensity = "low") {
    const timeline = anime.timeline({
      easing: "easeInOutQuad",
      duration: 1000,
    });

    if (intensity === "low") {
      timeline
        .add({
          targets: [this.leftEye, this.rightEye],
          backgroundColor: "#CD5C5C",
          scaleX: 0.9,
          scaleY: 0.9,
          borderRadius: "55%",
          duration: 1000,
        })
        .add(
          {
            targets: [this.upperLeftEyelid],
            translateY: "25%",
            rotate: "2deg",
            duration: 1000,
          },
          0
        )
        .add(
          {
            targets: [this.upperRightEyelid],
            translateY: "25%",
            rotate: "-2deg",
            duration: 1000,
          },
          0
        )
        .add(
          {
            targets: [this.lowerLeftEyelid],
            translateY: "-5%",
            rotate: "-2deg",
            duration: 1000,
          },
          0
        )
        .add(
          {
            targets: [this.lowerRightEyelid],
            translateY: "-5%",
            rotate: "2deg",
            duration: 1000,
          },
          0
        )
        .add({
          targets: this.mouth,
          backgroundColor: "#FF6347",
          borderRadius: "50% 50% 0% 0%",
          scaleX: 1,
          scaleY: 1,
          duration: 1000,
        }, 0);
    } else {
      timeline
        .add({
          targets: [this.leftEye, this.rightEye],
          backgroundColor: "#8B0000",
          scaleX: 0.8,
          scaleY: 0.8,
          borderRadius: "30%",
          translateX: ["-2%", "2%"],
          duration: 1000,
        })
        .add(
          {
            targets: [this.upperLeftEyelid],
            translateY: "15%",
            rotate: "5deg",
            duration: 1000,
          },
          0
        )
        .add(
          {
            targets: [this.upperRightEyelid],
            translateY: "15%",
            rotate: "-5deg",
            duration: 1000,
          },
          0
        )
        .add(
          {
            targets: [this.lowerLeftEyelid],
            translateY: "-10%",
            rotate: "-5deg",
            duration: 1000,
          },
          0
        )
        .add(
          {
            targets: [this.lowerRightEyelid],
            translateY: "-10%",
            rotate: "5deg",
            duration: 1000,
          },
          0
        )
        .add({
          targets: this.mouth,
          backgroundColor: "#D2042D",
          width: "12vmin",
          height: "4vmin",
          borderRadius: "50% 50% 0% 0%",
          translateX: "0%",
          translateY: "0%",
          scaleX: 1.2,
          scaleY: 0.8,
          duration: 1000,
        }, 0);
    }
  }
}

const face = new FaceController({
  leftEye: document.querySelector(".left.eye"),
  rightEye: document.querySelector(".right.eye"),
  mouth: document.querySelector(".mouth"),
  upperLeftEyelid: document.querySelector(".left .eyelid.upper"),
  upperRightEyelid: document.querySelector(".right .eyelid.upper"),
  lowerLeftEyelid: document.querySelector(".left .eyelid.lower"),
  lowerRightEyelid: document.querySelector(".right .eyelid.lower"),
  face: document.querySelector(".face"),
});

const socket = io();

socket.on("change-expression", (choice) => {
  switch (choice) {
    case "breathing":
      face.startBreathing();
      break;
    case "listening":
      face.expressListening();
      break;
    case "happy:low":
      face.expressHappy("low");
      break;
    case "happy:high":
      face.expressHappy("high");
      break;
    case "happy":
      face.expressHappy();
      break;
    case "sad:low":
      face.expressSad("low");
      break;
    case "sad:high":
      face.expressSad("high");
      break;
    case "sad":
      face.expressSad();
      break;
    case "angry:low":
      face.expressAngry("low");
      break;
    case "angry:high":
      face.expressAngry("high");
      break;
    case "angry":
      face.expressAngry();
      break;
    case "surprised:low":
      face.expressSurprised("low");
      break;
    case "surprised:high":
      face.expressSurprised("high");
      break;
    case "surprised":
      face.expressSurprised();
      break;
    case "stressed:low":
      face.expressStressed("low");
      break;
    case "stressed:high":
      face.expressStressed("high");
      break;
    case "stressed":
      face.expressStressed();
      break;
    case "calm:low":
      face.expressCalm("low");
      break;
    case "calm:high":
      face.expressCalm("high");
      break;
    case "calm":
      face.expressCalm();
      break;
    case "confused:low":
      face.expressConfused("low");
      break;
    case "confused:high":
      face.expressConfused("high");
      break;
    case "confused":
      face.expressConfused();
      break;
    case "concern:low":
      face.expressConcern("low");
      break;
    case "concern:high":
      face.expressConcern("high");
      break;
    case "concern":
      face.expressConcern();
      break;
    case "fear:low":
      face.expressFear("low");
      break;
    case "fear:high":
      face.expressFear("high");
      break;
    case "fear":
      face.expressFear();
      break;
    case "disgust:low":
      face.expressDisgust("low");
      break;
    case "disgust:high":
      face.expressDisgust("high");
      break;
    case "disgust":
      face.expressDisgust();
      break;
    case "shocked:low":
      face.expressShocked("low");
      break;
    case "shocked:high":
      face.expressShocked("high");
      break;
    case "shocked":
      face.expressShocked();
      break;
    case "tired:low":
      face.expressTired("low");
      break;
    case "tired:high":
      face.expressTired("high");
      break;
    case "tired":
      face.expressTired();
      break;
    case "interested:low":
      face.expressInterested("low");
      break;
    case "interested:high":
      face.expressInterested("high");
      break;
    case "interested":
      face.expressInterested();
      break;
    case "sorrow:low":
      face.expressSorrow("low");
      break;
    case "sorrow:high":
      face.expressSorrow("high");
      break;
    case "sorrow":
      face.expressSorrow();
      break;
    case "excitement:low":
      face.expressExcitement("low");
      break;
    case "excitement:high":
      face.expressExcitement("high");
      break;
    case "excitement":
      face.expressExcitement();
      break;
    case "anger:low":
      face.expressAnger("low");
      break;
    case "anger:high":
      face.expressAnger("high");
      break;
    case "anger":
      face.expressAnger();
      break;
    case "thinking":
      face.expressThinking();
      break;
    case "talking":
      face.startTalking();
      break;
    case "blinking":
      face.startBlinking();
      break;
    case "stopBlinking":
      face.stopBlinking();
      break;
    case "stopTalking":
      face.stopTalking();
      break;
    case "reset":
      face.resetToOriginalState();
      break;
    default:
      console.log("Unknown expression command received:", choice);
      break;
  }
});

socket.on("execute-expression", (data) => {
  const { program } = data;
  try {
    const func = new Function("elements", program);
    func.call(this, face);
  } catch (error) {
    console.log("Error executing received code:", error);
  }
});

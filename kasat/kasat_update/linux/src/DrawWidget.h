#pragma once
#include <QWidget>
#include <QColor>
#include <QPen>
#include <QBrush>
#include "main.h"

class DrawWidget : public QWidget {
    Q_OBJECT
public:
    explicit DrawWidget(QWidget* parent = nullptr);

    void setOffsets(int x, int y) { this->offsetX = x; this->offsetY = y; }
    void setScale(double s) { this->scale = s; update(); }
    void autoFit();
    void setDisplayMode(bool showMeasure) { this->showMeasure = showMeasure; update(); }
    QColor getMeasureColor(double measure, double maxMeasure) const;

protected:
    void paintEvent(QPaintEvent* event) override;
    void resizeEvent(QResizeEvent* event) override;

private:
    int offsetX = 400;
    int offsetY = 300;
    double scale = 200.0;
    bool showMeasure = false;
};

